"""One patient turn: user text -> LLM <-> tools loop -> spoken reply.

All LLM and tool calls are timed and written to agent_events.
"""
import copy
import json
import time
from typing import Optional

from sqlalchemy.orm import Session

from ..config import now_local
from ..models import AgentEvent, Appointment, Conversation, parse_appointment_id
from ..services.scheduling import appointment_to_dict
from .llm import LLMError, get_llm
from .prompt import SUMMARY_PROMPT, build_system_prompt
from .tools import TOOL_DECLARATIONS, execute_tool

MAX_TOOL_ROUNDS = 6
MAX_HISTORY = 40
FALLBACK_REPLY = "I'm sorry, I'm having trouble with our system right now, so I couldn't complete that. Please try again in a moment."

# Higher number wins when deciding a conversation's main intent.
INTENT_PRIORITY = {
    "doctor_info": 1,
    "clinic_info": 1,
    "check_availability": 2,
    "lookup_appointment": 3,
    "cancel_appointment": 4,
    "reschedule_appointment": 4,
    "book_appointment": 4,
}
TOOL_INTENT = {
    "get_doctors": "doctor_info",
    "get_clinic_information": "clinic_info",
    "check_availability": "check_availability",
    "get_appointment": "lookup_appointment",
    "book_appointment": "book_appointment",
    "cancel_appointment": "cancel_appointment",
    "reschedule_appointment": "reschedule_appointment",
}
SUCCESS_OUTCOME = {
    "book_appointment": "booked",
    "cancel_appointment": "cancelled",
    "reschedule_appointment": "rescheduled",
}


def _trim_history(history: list) -> list:
    if len(history) <= MAX_HISTORY:
        return history
    # Cut at a user text turn so function calls/responses stay paired.
    for i in range(len(history) - MAX_HISTORY, len(history)):
        h = history[i]
        if h["role"] == "user" and any("text" in p for p in h["parts"]):
            return history[i:]
    return history[-MAX_HISTORY:]


def log_event(db: Session, conv: Conversation, event_type: str, latency_ms: Optional[int] = None, **meta) -> None:
    db.add(AgentEvent(conversation_id=conv.id, event_type=event_type, latency_ms=latency_ms, event_metadata=meta or None))


def _appointment_details(result: dict) -> dict:
    return result.get("booking_details") or result.get("updated_appointment_details") or result.get("appointment") or {}


def _completed_writes(tool_calls: list) -> list:
    return [t for t in tool_calls if t["name"] in SUCCESS_OUTCOME and t["result"].get("success")]


def _confirmation(tool_calls: list) -> str:
    """Plain confirmation of what the database accepted, for when the LLM gives no reply."""
    sentences = []
    for t in _completed_writes(tool_calls):
        d = _appointment_details(t["result"])
        action = {"booked": "is booked for", "cancelled": "has been cancelled. It was for",
                  "rescheduled": "has been moved to"}[SUCCESS_OUTCOME[t["name"]]]
        sentences.append(f"Your appointment {d['appointment_id']} with {d['doctor_name']} {action} {d['display']}.")
    return " ".join(sentences)


def _update_outcome(conv: Conversation, tool: str, result: dict) -> None:
    intent = TOOL_INTENT.get(tool)
    if intent and INTENT_PRIORITY.get(intent, 0) >= INTENT_PRIORITY.get(conv.intent or "", 0):
        conv.intent = intent
    if tool in SUCCESS_OUTCOME:
        if result.get("success"):
            conv.outcome = SUCCESS_OUTCOME[tool]
            details = _appointment_details(result)
            conv.appointment_id = parse_appointment_id(details.get("appointment_id"))
            conv.patient_name = details.get("patient_name") or conv.patient_name
        elif conv.outcome not in SUCCESS_OUTCOME.values() and result.get("error") != "confirmation_required":
            conv.outcome = f"{tool.split('_')[0]}_failed"
    elif conv.outcome is None and tool in ("get_doctors", "get_clinic_information", "check_availability", "get_appointment"):
        conv.outcome = "information_provided"


def handle_turn(db: Session, conv: Conversation, user_text: str) -> dict:
    turn_start = time.perf_counter()
    transcript = list(conv.transcript or [])
    transcript.append({"role": "user", "text": user_text, "ts": now_local().isoformat(timespec="seconds")})

    history = copy.deepcopy(conv.llm_history or [])
    history.append({"role": "user", "parts": [{"text": user_text}]})
    state = copy.deepcopy(conv.state or {})
    system = build_system_prompt(db)
    llm = get_llm()

    reply, tool_calls, ended, error = None, [], False, None
    llm_ms_total = tool_ms_total = 0

    try:
        for round_no in range(MAX_TOOL_ROUNDS):
            resp = llm.generate(system, _trim_history(history), TOOL_DECLARATIONS)
            llm_ms_total += resp.latency_ms
            log_event(
                db, conv, "llm", resp.latency_ms, round=round_no, model=resp.model,
                prompt_tokens=resp.usage.get("promptTokenCount"),
                output_tokens=resp.usage.get("candidatesTokenCount"),
                function_calls=[c["name"] for c in resp.function_calls],
                fallback_errors=resp.fallback_errors or None,
            )
            history.append({"role": "model", "parts": resp.parts or [{"text": ""}]})

            calls = resp.function_calls
            if not calls:
                reply = resp.text
                break

            responses = []
            for call in calls:
                name, args = call.get("name"), call.get("args") or {}
                db.commit()  # keep events logged so far even if the tool has to roll back
                t0 = time.perf_counter()
                result = execute_tool(db, name, args, state, user_text)
                ms = int((time.perf_counter() - t0) * 1000)
                tool_ms_total += ms
                log_event(db, conv, "tool", ms, tool=name, args=args, success=bool(result.get("success")),
                          error=result.get("error"))
                tool_calls.append({"name": name, "args": args, "result": result, "latency_ms": ms})
                _update_outcome(conv, name, result)
                if name == "end_conversation":
                    ended = True
                fr = {"name": name, "response": result}
                if call.get("id"):
                    fr["id"] = call["id"]  # newer Gemini models pair responses to calls by id
                responses.append({"functionResponse": fr})
            history.append({"role": "user", "parts": responses})

            # Ending the call needs no further LLM round: use its goodbye, or a standard one.
            if ended:
                reply = resp.text or f"{_confirmation(tool_calls)} Thank you for contacting us. Goodbye!".strip()
                break
        if not reply:
            reply = _confirmation(tool_calls)
            if not reply:
                reply, error = FALLBACK_REPLY, "no_reply"
            if history[-1]["role"] == "model":
                history.pop()  # the empty model message
            history.append({"role": "model", "parts": [{"text": reply}]})
    except LLMError as e:
        log_event(db, conv, "error", None, stage="llm", detail=str(e)[:300])  # details are for admins only
        reply = _confirmation(tool_calls)
        if reply:
            # The change is already saved, so confirm it and keep it in the LLM's memory.
            history.append({"role": "model", "parts": [{"text": reply}]})
        else:
            reply, error = FALLBACK_REPLY, "llm_unavailable"
            # Drop the unanswered user turn from LLM history so the next turn starts clean.
            history = copy.deepcopy(conv.llm_history or [])

    transcript.append({
        "role": "assistant",
        "text": reply,
        "ts": now_local().isoformat(timespec="seconds"),
        "tools": [{"name": t["name"], "success": bool(t["result"].get("success"))} for t in tool_calls] or None,
    })
    total_ms = int((time.perf_counter() - turn_start) * 1000)
    log_event(db, conv, "turn", total_ms, llm_ms=llm_ms_total, tool_ms=tool_ms_total, error=error)

    conv.transcript = transcript
    conv.llm_history = history
    conv.state = state
    if state.get("patient_name"):
        conv.patient_name = state["patient_name"]
    db.commit()

    writes = _completed_writes(tool_calls)
    return {
        "reply": reply,
        "tool_calls": tool_calls,
        "booking": writes[-1]["result"] if writes else None,
        "ended": ended,
        "error": error,
        "latency": {"total_ms": total_ms, "llm_ms": llm_ms_total, "tool_ms": tool_ms_total},
    }


def summarize(db: Session, conv: Conversation) -> dict:
    """Structured fields come from DB/tool data; only the narrative uses the LLM."""
    state = conv.state or {}
    tool_events = [e for e in conv.events if e.event_type == "tool"]
    appt = None
    if conv.appointment_id:
        a = db.get(Appointment, conv.appointment_id)
        appt = appointment_to_dict(a) if a else None

    summary = {
        "patient_name": conv.patient_name,
        "main_intent": conv.intent or "general_enquiry",
        "doctor_requested": (appt or {}).get("doctor_name") or state.get("doctor_requested"),
        "appointment_date": (appt or {}).get("appointment_date") or state.get("requested_date"),
        "appointment_time": (appt or {}).get("appointment_time"),
        "booking_outcome": conv.outcome or "no_action",
        "appointment_id": (appt or {}).get("appointment_id"),
        "tools_used": [e.event_metadata.get("tool") for e in tool_events if e.event_metadata],
        "unresolved_requests": [],
        "narrative": None,
    }

    user_turns = [t for t in (conv.transcript or []) if t["role"] == "user"]
    if not user_turns:
        summary["narrative"] = "The patient did not say anything."
        return summary

    lines = "\n".join(f"{t['role'].upper()}: {t['text']}" for t in conv.transcript)
    tool_lines = "\n".join(
        f"- {e.event_metadata.get('tool')}: success={e.event_metadata.get('success')} error={e.event_metadata.get('error')}"
        for e in tool_events if e.event_metadata
    ) or "none"
    prompt = f"TRANSCRIPT:\n{lines}\n\nTOOL RESULTS:\n{tool_lines}\n\nFINAL OUTCOME: {summary['booking_outcome']}"
    try:
        resp = get_llm().generate(SUMMARY_PROMPT, [{"role": "user", "parts": [{"text": prompt}]}], json_mode=True)
        log_event(db, conv, "llm", resp.latency_ms, purpose="summary")
        data = json.loads(resp.text)
        summary["narrative"] = str(data.get("narrative") or "")[:600]
        summary["unresolved_requests"] = [str(x)[:200] for x in (data.get("unresolved_requests") or [])][:5]
    except (LLMError, ValueError, AttributeError):
        summary["narrative"] = "Automatic summary unavailable; see structured fields and transcript."
    return summary

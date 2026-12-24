"""Patient conversation endpoints (session-scoped) and admin conversation views."""
import uuid
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agent import orchestrator
from ..agent.prompt import GREETING
from ..agent.tools import execute_tool
from ..auth import require_admin, verify_token
from ..config import now_local
from ..database import get_db
from ..models import Conversation, RecordId, format_appointment_id

router = APIRouter(prefix="/api")

CLIENT_EVENT_TYPES = {"stt", "tts", "tts_duration", "e2e"}
MAX_CLIENT_LATENCY_MS = 300_000


class ClientTiming(BaseModel):
    stt_ms: Optional[int] = None
    stt_provider: str = Field(default="web_speech", max_length=40)


class Message(BaseModel):
    session_id: str
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    client_timing: Optional[ClientTiming] = None


class ClientEventMetadata(BaseModel):
    provider: Optional[str] = Field(default=None, max_length=40)
    input: Optional[str] = Field(default=None, max_length=40)
    voice_output: Optional[bool] = None


class ClientEvent(BaseModel):
    event_type: str
    latency_ms: Optional[int] = None
    metadata: ClientEventMetadata = ClientEventMetadata()


class ClientEvents(BaseModel):
    session_id: str
    events: list[ClientEvent] = Field(max_length=20)


class SessionRef(BaseModel):
    session_id: str


def _clamp_latency(ms: Optional[int]) -> Optional[int]:
    """Browser timings are untrusted: keep them in a sane range."""
    return None if ms is None else max(0, min(ms, MAX_CLIENT_LATENCY_MS))


def _get_session_conv(db: Session, conversation_id: int, session_id: str) -> Conversation:
    conv = db.get(Conversation, conversation_id)
    if conv is None or conv.session_id != session_id:
        raise HTTPException(404, "Conversation not found.")
    return conv


def conv_to_dict(c: Conversation, detail: bool = False) -> dict:
    end = c.ended_at
    data = {
        "conversation_id": c.id,
        "session_id": c.session_id,
        "started_at": c.started_at.isoformat(timespec="seconds"),
        "ended_at": end.isoformat(timespec="seconds") if end else None,
        "duration_seconds": int((end - c.started_at).total_seconds()) if end else None,
        "patient_name": c.patient_name,
        "intent": c.intent,
        "outcome": c.outcome,
        "appointment_id": format_appointment_id(c.appointment_id) if c.appointment_id else None,
        "message_count": len(c.transcript or []),
        "summary": c.summary,
    }
    if detail:
        data["transcript"] = c.transcript
        data["events"] = [
            {
                "id": e.id,
                "event_type": e.event_type,
                "timestamp": e.event_timestamp.isoformat(timespec="milliseconds"),
                "latency_ms": e.latency_ms,
                "metadata": e.event_metadata,
            }
            for e in c.events
        ]
    return data


# ---------- patient-facing ----------

@router.post("/conversations", status_code=201)
def start_conversation(db: Session = Depends(get_db)):
    conv = Conversation(
        session_id=uuid.uuid4().hex,
        transcript=[{"role": "assistant", "text": GREETING, "ts": now_local().isoformat(timespec="seconds")}],
        llm_history=[],
        state={},
    )
    db.add(conv)
    db.commit()
    return {"conversation_id": conv.id, "session_id": conv.session_id, "greeting": GREETING}


def _chat(db: Session, conversation_id: RecordId, body: Message) -> dict:
    conv = _get_session_conv(db, conversation_id, body.session_id)
    if conv.ended_at:
        raise HTTPException(409, "This conversation has ended. Please start a new one.")
    timing = body.client_timing
    if timing and timing.stt_ms is not None:
        orchestrator.log_event(db, conv, "stt", _clamp_latency(timing.stt_ms), provider=timing.stt_provider)
    return orchestrator.handle_turn(db, conv, body.text)


@router.post("/conversations/{conversation_id}/messages")
def post_message(conversation_id: RecordId, body: Message, db: Session = Depends(get_db)):
    return _chat(db, conversation_id, body)


class AgentChat(Message):
    conversation_id: RecordId


@router.post("/agent/chat")
def agent_chat(body: AgentChat, db: Session = Depends(get_db)):
    return _chat(db, body.conversation_id, body)


@router.post("/conversations/{conversation_id}/events", status_code=204)
def post_client_events(conversation_id: RecordId, body: ClientEvents, db: Session = Depends(get_db)):
    conv = _get_session_conv(db, conversation_id, body.session_id)
    for ev in body.events:
        if ev.event_type not in CLIENT_EVENT_TYPES:
            continue
        orchestrator.log_event(db, conv, ev.event_type, _clamp_latency(ev.latency_ms),
                               source="browser", **ev.metadata.model_dump(exclude_none=True))
    db.commit()


@router.post("/conversations/{conversation_id}/end")
def end_conversation(conversation_id: RecordId, body: SessionRef, db: Session = Depends(get_db)):
    conv = _get_session_conv(db, conversation_id, body.session_id)
    if conv.ended_at is None:
        conv.ended_at = now_local()
        conv.outcome = conv.outcome or "no_action"
        # Commit first: the summary makes a slow LLM call, and SQLite allows only one
        # writer, so an open write transaction here would block every other booking.
        db.commit()
        conv.summary = orchestrator.summarize(db, conv)
        db.commit()
    return conv_to_dict(conv)


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(
    conversation_id: RecordId,
    session_id: Optional[str] = None,
    authorization: str = Header(default=""),
    db: Session = Depends(get_db),
):
    """Patients can wipe their own demo conversation; admins can delete any."""
    conv = db.get(Conversation, conversation_id)
    is_admin = verify_token(authorization.removeprefix("Bearer ").strip())
    if conv is None or not (is_admin or (session_id and conv.session_id == session_id)):
        raise HTTPException(404, "Conversation not found.")
    db.delete(conv)
    db.commit()


# ---------- admin ----------

@router.get("/conversations", dependencies=[Depends(require_admin)])
def list_conversations(limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)):
    convs = db.scalars(select(Conversation).order_by(Conversation.id.desc()).limit(limit))
    return [conv_to_dict(c) for c in convs]


@router.get("/conversations/{conversation_id}", dependencies=[Depends(require_admin)])
def get_conversation(conversation_id: RecordId, db: Session = Depends(get_db)):
    conv = db.get(Conversation, conversation_id)
    if conv is None:
        raise HTTPException(404, "Conversation not found.")
    return conv_to_dict(conv, detail=True)


class ToolCall(BaseModel):
    name: str
    args: dict = {}


@router.post("/agent/tool", dependencies=[Depends(require_admin)])
def run_tool(body: ToolCall, db: Session = Depends(get_db)):
    """Debug endpoint: run an agent tool directly (no LLM, guards off)."""
    return execute_tool(db, body.name, body.args, {}, "", enforce_guards=False)

"""Admin dashboard statistics."""
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import require_admin
from ..config import now_local
from ..database import get_db
from ..models import STATUS_BOOKED, STATUS_CANCELLED, AgentEvent, Appointment, Conversation
from .conversations import conv_to_dict

router = APIRouter(prefix="/api")


@router.get("/metrics/overview", dependencies=[Depends(require_admin)])
def overview(db: Session = Depends(get_db)):
    today = now_local().date()

    def count(*where):
        return db.scalar(select(func.count(Appointment.id)).where(*where)) or 0

    total_convs = db.scalar(select(func.count(Conversation.id))) or 0
    booked_convs = db.scalar(select(func.count(Conversation.id)).where(Conversation.outcome == "booked")) or 0
    recent = db.scalars(select(Conversation).order_by(Conversation.id.desc()).limit(6))
    return {
        "total_appointments": count(),
        "todays_appointments": count(Appointment.appointment_date == today, Appointment.status == STATUS_BOOKED),
        "upcoming_appointments": count(Appointment.appointment_date >= today, Appointment.status == STATUS_BOOKED),
        "cancelled_appointments": count(Appointment.status == STATUS_CANCELLED),
        "total_conversations": total_convs,
        "conversations_with_booking": booked_convs,
        "recent_conversations": [conv_to_dict(c) for c in recent],
    }


def _stats(values: list[int]) -> dict:
    if not values:
        return {"count": 0, "avg_ms": None, "p50_ms": None, "p95_ms": None, "max_ms": None}
    s = sorted(values)

    def pick(q: float) -> int:
        return s[round(q * (len(s) - 1))]

    return {"count": len(s), "avg_ms": int(sum(s) / len(s)), "p50_ms": pick(0.5), "p95_ms": pick(0.95), "max_ms": s[-1]}


LABELS = {
    "stt": "Speech-to-text",
    "llm": "LLM call",
    "tool": "Tool execution",
    "turn": "Backend turn (LLM + tools)",
    "tts": "TTS start delay",
    "tts_duration": "TTS playback",
    "e2e": "End-to-end response",
}


@router.get("/metrics/latency", dependencies=[Depends(require_admin)])
def latency(db: Session = Depends(get_db)):
    rows = db.execute(
        select(AgentEvent.event_type, AgentEvent.latency_ms, AgentEvent.event_metadata, AgentEvent.event_timestamp)
        .where(AgentEvent.latency_ms.is_not(None))
        .order_by(AgentEvent.id)
    ).all()
    by_type: dict[str, list[int]] = {}
    tool_stats: dict[str, dict] = {}
    recent_turns = []
    for etype, ms, meta, ts in rows:
        meta = meta or {}
        if etype == "llm" and meta.get("purpose") == "summary":
            continue
        by_type.setdefault(etype, []).append(ms)
        if etype == "tool":
            t = tool_stats.setdefault(meta.get("tool", "?"), {"calls": 0, "success": 0, "latencies": []})
            t["calls"] += 1
            t["success"] += 1 if meta.get("success") else 0
            t["latencies"].append(ms)
        if etype in ("turn", "e2e"):
            recent_turns.append({"type": etype, "ms": ms, "ts": ts.isoformat(timespec="seconds")})

    return {
        "stages": [{"key": k, "label": LABELS[k], **_stats(by_type.get(k, []))} for k in LABELS],
        "tools": [
            {"tool": name, "calls": t["calls"], "success_rate": round(t["success"] / t["calls"], 3),
             "avg_ms": int(sum(t["latencies"]) / len(t["latencies"]))}
            for name, t in sorted(tool_stats.items())
        ],
        "recent": recent_turns[-80:],
    }

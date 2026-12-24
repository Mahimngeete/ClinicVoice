from datetime import date, datetime, time
from typing import Annotated, Optional

from pydantic import Field
from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Index, Integer, String, Time
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .config import now_local
from .database import Base

APPOINTMENT_ID_OFFSET = 1000
MAX_DB_ID = 2**63 - 1  # largest integer SQLite can store
RecordId = Annotated[int, Field(ge=1, le=MAX_DB_ID)]  # request parameter type for primary keys

STATUS_BOOKED = "booked"
STATUS_CANCELLED = "cancelled"


def format_appointment_id(pk: int) -> str:
    return f"CV-{pk + APPOINTMENT_ID_OFFSET}"


def parse_appointment_id(value) -> Optional[int]:
    """Accepts 'CV-1001', 'cv 1001', '1001' and returns the DB primary key."""
    if value is None:
        return None
    digits = "".join(ch for ch in str(value) if ch.isdecimal())
    if not digits:
        return None
    pk = int(digits) - APPOINTMENT_ID_OFFSET
    return pk if 0 < pk <= MAX_DB_ID else None


class Doctor(Base):
    __tablename__ = "doctors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    specialization: Mapped[str] = mapped_column(String(120))
    available_days: Mapped[list] = mapped_column(JSON)  # e.g. ["Mon", "Tue"]
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    break_start: Mapped[Optional[time]] = mapped_column(Time, nullable=True)
    break_end: Mapped[Optional[time]] = mapped_column(Time, nullable=True)
    slot_duration_minutes: Mapped[int] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Patient(Base):
    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    phone_number: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_local)


class Appointment(Base):
    __tablename__ = "appointments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"))
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"))
    appointment_date: Mapped[date] = mapped_column(Date)
    appointment_time: Mapped[time] = mapped_column(Time)
    status: Mapped[str] = mapped_column(String(20), default=STATUS_BOOKED)
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    cancellation_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_local)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_local, onupdate=now_local)

    patient: Mapped[Patient] = relationship(lazy="joined")
    doctor: Mapped[Doctor] = relationship(lazy="joined")

    # The core double-booking guard: at most one *active* appointment per doctor/slot.
    # Cancelled rows are excluded so a cancelled slot can be booked again.
    __table_args__ = (
        Index(
            "uq_active_doctor_slot",
            "doctor_id",
            "appointment_date",
            "appointment_time",
            unique=True,
            sqlite_where=(status == STATUS_BOOKED),
            postgresql_where=(status == STATUS_BOOKED),
        ),
    )

    @property
    def public_id(self) -> str:
        return format_appointment_id(self.id)


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=now_local)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    transcript: Mapped[list] = mapped_column(JSON, default=list)
    # Raw LLM message history (incl. function calls) so context survives across turns.
    llm_history: Mapped[list] = mapped_column(JSON, default=list)
    # Server-side agent state (e.g. which doctor/date slots were actually checked).
    state: Mapped[dict] = mapped_column(JSON, default=dict)
    summary: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    intent: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    outcome: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    appointment_id: Mapped[Optional[int]] = mapped_column(ForeignKey("appointments.id"), nullable=True)
    patient_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)

    events: Mapped[list["AgentEvent"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="AgentEvent.id"
    )


class AgentEvent(Base):
    __tablename__ = "agent_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    event_type: Mapped[str] = mapped_column(String(40))  # stt | llm | tool | tts | turn
    event_timestamp: Mapped[datetime] = mapped_column(DateTime, default=now_local)
    latency_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    event_metadata: Mapped[Optional[dict]] = mapped_column("metadata", JSON, nullable=True)

    conversation: Mapped[Conversation] = relationship(back_populates="events")

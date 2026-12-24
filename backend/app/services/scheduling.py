"""Appointment engine: availability, booking, cancellation, rescheduling.

Every function validates its own input and returns plain dicts so the same code
serves both the REST API and the LLM tools. The LLM never touches the DB directly.
"""
import re
import unicodedata
from datetime import date, datetime, time, timedelta
from typing import Optional

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import now_local
from ..models import (
    MAX_DB_ID,
    STATUS_BOOKED,
    STATUS_CANCELLED,
    Appointment,
    Doctor,
    Patient,
    parse_appointment_id,
)

DAY_CODES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MAX_DAYS_AHEAD = 60


class SchedulingError(Exception):
    def __init__(self, message: str, code: str = "invalid_request"):
        super().__init__(message)
        self.message = message
        self.code = code


# ---------- parsing helpers ----------

def parse_date(value) -> date:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError as e:
        raise SchedulingError(f"Invalid date '{value}'. Use YYYY-MM-DD.", "invalid_date") from e


_TIME_RE = re.compile(r"^\s*(\d{1,2})(?::(\d{2}))?\s*([ap]\.?\s*m\.?)?\s*$", re.I)


def parse_time(value) -> time:
    if isinstance(value, time):
        return value
    m = _TIME_RE.match(str(value))
    if not m:
        raise SchedulingError(f"Invalid time '{value}'. Use HH:MM (24-hour).", "invalid_time")
    hour, minute = int(m.group(1)), int(m.group(2) or 0)
    meridiem = (m.group(3) or "").lower().replace(".", "").replace(" ", "")
    if meridiem:
        if not 1 <= hour <= 12:
            raise SchedulingError(f"Invalid time '{value}'.", "invalid_time")
        hour = hour % 12 + (12 if meridiem == "pm" else 0)
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise SchedulingError(f"Invalid time '{value}'.", "invalid_time")
    return time(hour, minute)


def fmt_time(t: time) -> str:
    return t.strftime("%I:%M %p").lstrip("0")


def fmt_date(d: date) -> str:
    return d.strftime("%A, %d %B %Y")


def normalize_name(name: str) -> str:
    """Case- and punctuation-insensitive form for comparing names, in any script."""
    text = unicodedata.normalize("NFKC", name or "").casefold()
    # Keep letters (L*) and combining marks (M*); marks are vowel signs in e.g. Hindi.
    return " ".join("".join(ch if unicodedata.category(ch)[0] in "LM" else " " for ch in text).split())


def clean_phone(phone) -> Optional[str]:
    if phone in (None, ""):
        return None
    digits = re.sub(r"[^\d+]", "", str(phone))
    if not 7 <= len(digits.lstrip("+")) <= 15:
        raise SchedulingError("Phone number looks invalid.", "invalid_phone")
    return digits


# ---------- serialization ----------

def doctor_to_dict(d: Doctor) -> dict:
    return {
        "doctor_id": d.id,
        "name": d.name,
        "specialization": d.specialization,
        "available_days": d.available_days,
        "working_hours": f"{fmt_time(d.start_time)} - {fmt_time(d.end_time)}",
        "start_time": d.start_time.strftime("%H:%M"),
        "end_time": d.end_time.strftime("%H:%M"),
        "break": f"{fmt_time(d.break_start)} - {fmt_time(d.break_end)}" if d.break_start and d.break_end else None,
        "slot_duration_minutes": d.slot_duration_minutes,
        "is_active": d.is_active,
    }


def appointment_to_dict(a: Appointment) -> dict:
    return {
        "appointment_id": a.public_id,
        "patient_name": a.patient.full_name,
        "phone_number": a.patient.phone_number,
        "doctor_id": a.doctor_id,
        "doctor_name": a.doctor.name,
        "specialization": a.doctor.specialization,
        "appointment_date": a.appointment_date.isoformat(),
        "appointment_time": a.appointment_time.strftime("%H:%M"),
        "display": f"{fmt_date(a.appointment_date)} at {fmt_time(a.appointment_time)}",
        "status": a.status,
        "created_at": a.created_at.isoformat(timespec="seconds"),
        "updated_at": a.updated_at.isoformat(timespec="seconds"),
        "cancelled_at": a.cancelled_at.isoformat(timespec="seconds") if a.cancelled_at else None,
    }


# ---------- core logic ----------

def get_doctor(db: Session, doctor_id, require_active: bool = True) -> Doctor:
    try:
        doctor_id = int(doctor_id)
    except (TypeError, ValueError, OverflowError) as e:
        raise SchedulingError(f"Invalid doctor_id '{doctor_id}'.", "invalid_doctor") from e
    doctor = db.get(Doctor, doctor_id) if 0 < doctor_id <= MAX_DB_ID else None
    if doctor is None:
        raise SchedulingError(f"No doctor with id {doctor_id}.", "doctor_not_found")
    if require_active and not doctor.is_active:
        raise SchedulingError(f"{doctor.name} is not currently taking appointments.", "doctor_inactive")
    return doctor


def generate_slots(doctor: Doctor, day: date) -> list[time]:
    """All slots in the doctor's working hours on that day, excluding the break."""
    if DAY_CODES[day.weekday()] not in doctor.available_days:
        return []
    slots, step = [], timedelta(minutes=doctor.slot_duration_minutes)
    cursor = datetime.combine(day, doctor.start_time)
    end = datetime.combine(day, doctor.end_time)
    while cursor + step <= end:
        slot_start, slot_end = cursor.time(), (cursor + step).time()
        in_break = (
            doctor.break_start
            and doctor.break_end
            and slot_start < doctor.break_end
            and slot_end > doctor.break_start
        )
        if not in_break:
            slots.append(slot_start)
        cursor += step
    return slots


def _validate_bookable_date(day: date, now: datetime) -> None:
    if day < now.date():
        raise SchedulingError(f"{fmt_date(day)} is in the past.", "date_in_past")
    if day > now.date() + timedelta(days=MAX_DAYS_AHEAD):
        raise SchedulingError(f"Appointments can only be booked up to {MAX_DAYS_AHEAD} days ahead.", "date_too_far")


def _booked_times(db: Session, doctor_id: int, day: date, exclude_pk: Optional[int] = None) -> set[time]:
    q = select(Appointment.appointment_time).where(
        Appointment.doctor_id == doctor_id,
        Appointment.appointment_date == day,
        Appointment.status == STATUS_BOOKED,
    )
    if exclude_pk:
        q = q.where(Appointment.id != exclude_pk)
    return set(db.scalars(q))


def _open_slots(db, doctor, day, now, exclude_pk=None) -> tuple[list[time], list[time]]:
    all_slots = generate_slots(doctor, day)
    booked = _booked_times(db, doctor.id, day, exclude_pk)
    available, unavailable = [], []
    for s in all_slots:
        past = day == now.date() and datetime.combine(day, s) <= now
        (unavailable if (s in booked or past) else available).append(s)
    return available, unavailable


def check_availability(db: Session, doctor_id, appointment_date, now: Optional[datetime] = None) -> dict:
    now = now or now_local()
    doctor = get_doctor(db, doctor_id)
    day = parse_date(appointment_date)
    _validate_bookable_date(day, now)
    base = {"doctor": doctor.name, "doctor_id": doctor.id, "date": day.isoformat(), "date_display": fmt_date(day)}
    if DAY_CODES[day.weekday()] not in doctor.available_days:
        return {
            **base,
            "status": "doctor_not_working",
            "available_slots": [],
            "unavailable_slots": [],
            "message": f"{doctor.name} does not work on {day.strftime('%A')}s. Working days: {', '.join(doctor.available_days)}.",
            "next_available_days": next_available_days(db, doctor.id, day, now=now),
        }
    available, unavailable = _open_slots(db, doctor, day, now)
    if not available:
        return {
            **base,
            "status": "fully_booked",
            "available_slots": [],
            "unavailable_slots": [s.strftime("%H:%M") for s in unavailable],
            "message": f"No slots left with {doctor.name} on {fmt_date(day)}.",
            "next_available_days": next_available_days(db, doctor.id, day + timedelta(days=1), now=now),
        }
    return {
        **base,
        "status": "available",
        "available_slots": [s.strftime("%H:%M") for s in available],
        "available_slots_display": [fmt_time(s) for s in available],
        "unavailable_slots": [s.strftime("%H:%M") for s in unavailable],
        "message": None,
    }


def _validate_slot(db, doctor, day, slot, now, exclude_pk=None) -> None:
    _validate_bookable_date(day, now)
    if DAY_CODES[day.weekday()] not in doctor.available_days:
        raise SchedulingError(f"{doctor.name} does not work on {day.strftime('%A')}s.", "doctor_not_working")
    if slot not in generate_slots(doctor, day):
        raise SchedulingError(
            f"{fmt_time(slot)} is not a valid slot for {doctor.name} "
            f"(hours {fmt_time(doctor.start_time)}-{fmt_time(doctor.end_time)}, "
            f"{doctor.slot_duration_minutes}-minute slots, no bookings during the lunch break).",
            "invalid_slot",
        )
    available, _ = _open_slots(db, doctor, day, now, exclude_pk)
    if slot not in available:
        raise SchedulingError(f"{fmt_time(slot)} on {fmt_date(day)} is no longer available.", "slot_taken")


def book_appointment(
    db: Session,
    patient_name,
    phone_number,
    doctor_id,
    appointment_date,
    appointment_time,
    now: Optional[datetime] = None,
) -> dict:
    now = now or now_local()
    name = " ".join(str(patient_name or "").split())
    if len(normalize_name(name)) < 2:
        raise SchedulingError("Patient full name is required.", "missing_name")
    phone = clean_phone(phone_number)
    doctor = get_doctor(db, doctor_id)
    day, slot = parse_date(appointment_date), parse_time(appointment_time)
    _validate_slot(db, doctor, day, slot, now)

    try:
        phone_match = Patient.phone_number.is_(None) if phone is None else Patient.phone_number == phone
        patient = db.scalar(
            select(Patient).where(Patient.full_name == name, phone_match).limit(1)
        ) or Patient(full_name=name, phone_number=phone)
        appt = Appointment(patient=patient, doctor=doctor, appointment_date=day, appointment_time=slot)
        db.add(appt)
        db.commit()
    except IntegrityError as e:
        # Lost a race against a concurrent booking: the unique index rejected it.
        db.rollback()
        raise SchedulingError(f"{fmt_time(slot)} on {fmt_date(day)} was just booked by someone else.", "slot_taken") from e
    db.refresh(appt)
    return {"success": True, "appointment_id": appt.public_id, "booking_details": appointment_to_dict(appt)}


def find_appointment(db: Session, appointment_id, patient_name=None) -> Appointment:
    """Look up by ID. Pass patient_name for patient-facing calls (None skips the check: admin only)."""
    pk = parse_appointment_id(appointment_id)
    appt = db.get(Appointment, pk) if pk else None
    if patient_name is None:
        if appt is None:
            raise SchedulingError(f"No appointment found with ID {appointment_id}.", "appointment_not_found")
    elif appt is None or normalize_name(patient_name) != normalize_name(appt.patient.full_name):
        # One message for both cases, so callers can't tell whether an ID exists.
        raise SchedulingError(
            f"No appointment found with ID {appointment_id} under that name.", "appointment_not_found"
        )
    return appt


def cancel_appointment(db: Session, appointment_id, patient_name=None, reason: Optional[str] = None) -> dict:
    appt = find_appointment(db, appointment_id, patient_name)
    if appt.status != STATUS_BOOKED:
        raise SchedulingError(f"Appointment {appt.public_id} is already {appt.status}.", "invalid_status")
    appt.status = STATUS_CANCELLED
    appt.cancelled_at = now_local()
    appt.cancellation_reason = reason or "Cancelled by patient"
    db.commit()
    db.refresh(appt)
    return {"success": True, "cancellation_status": "cancelled", "appointment": appointment_to_dict(appt)}


def reschedule_appointment(
    db: Session, appointment_id, new_date, new_time, patient_name=None, now: Optional[datetime] = None
) -> dict:
    now = now or now_local()
    appt = find_appointment(db, appointment_id, patient_name)
    if appt.status != STATUS_BOOKED:
        raise SchedulingError(f"Appointment {appt.public_id} is {appt.status} and cannot be rescheduled.", "invalid_status")
    doctor = get_doctor(db, appt.doctor_id)
    day, slot = parse_date(new_date), parse_time(new_time)
    if day == appt.appointment_date and slot == appt.appointment_time:
        raise SchedulingError("That is already the current appointment time.", "same_slot")
    _validate_slot(db, doctor, day, slot, now, exclude_pk=appt.id)

    previous = {"date": appt.appointment_date.isoformat(), "time": appt.appointment_time.strftime("%H:%M")}
    try:
        appt.appointment_date, appt.appointment_time = day, slot
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise SchedulingError(f"{fmt_time(slot)} on {fmt_date(day)} was just booked by someone else.", "slot_taken") from e
    db.refresh(appt)
    return {"success": True, "previous_slot": previous, "updated_appointment_details": appointment_to_dict(appt)}


def next_available_days(db: Session, doctor_id, start_date, limit: int = 3, now: Optional[datetime] = None) -> list[dict]:
    """Helper for suggesting alternatives when a day is full."""
    now = now or now_local()
    doctor = get_doctor(db, doctor_id)
    day, found = max(parse_date(start_date), now.date()), []
    for _ in range(MAX_DAYS_AHEAD):
        if day > now.date() + timedelta(days=MAX_DAYS_AHEAD):
            break
        available, _ = _open_slots(db, doctor, day, now)
        if available:
            found.append({
                "date": day.isoformat(),
                "date_display": fmt_date(day),
                "first_slots": [fmt_time(s) for s in available[:4]],
                "slot_count": len(available),
            })
            if len(found) >= limit:
                break
        day += timedelta(days=1)
    return found

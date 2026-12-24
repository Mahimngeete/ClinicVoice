"""Tools exposed to the LLM, and the guarded executor that runs them.

The LLM can only act through these functions. Every call is validated by the
scheduling service; write operations are additionally guarded so the model
cannot book/cancel/reschedule without (a) a real availability check and
(b) an explicit "yes" from the patient in their latest message.
"""
import logging
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Doctor
from ..seed import CLINIC_INFO
from ..services import scheduling as svc

logger = logging.getLogger(__name__)

TOOL_DECLARATIONS = [
    {
        "name": "get_doctors",
        "description": "List the clinic's active doctors with their specialization, working days and hours.",
    },
    {
        "name": "get_clinic_information",
        "description": "Clinic name, address, opening hours and services.",
    },
    {
        "name": "check_availability",
        "description": "Get the real free appointment slots for a doctor on a date. Must be called before offering times, booking or rescheduling.",
        "parameters": {
            "type": "object",
            "properties": {
                "doctor_id": {"type": "integer", "description": "Doctor ID from get_doctors."},
                "appointment_date": {"type": "string", "description": "Date in YYYY-MM-DD format."},
            },
            "required": ["doctor_id", "appointment_date"],
        },
    },
    {
        "name": "book_appointment",
        "description": "Book an appointment. Only call after check_availability AND after the patient explicitly confirmed the read-back details.",
        "parameters": {
            "type": "object",
            "properties": {
                "patient_name": {"type": "string", "description": "Patient's full name."},
                "phone_number": {"type": "string", "description": "Optional contact number; empty string if not given."},
                "doctor_id": {"type": "integer"},
                "appointment_date": {"type": "string", "description": "YYYY-MM-DD"},
                "appointment_time": {"type": "string", "description": "HH:MM 24-hour, exactly one of the available_slots."},
            },
            "required": ["patient_name", "doctor_id", "appointment_date", "appointment_time"],
        },
    },
    {
        "name": "get_appointment",
        "description": "Look up an existing appointment. Requires the appointment ID and the patient's full name.",
        "parameters": {
            "type": "object",
            "properties": {
                "appointment_id": {"type": "string", "description": "e.g. CV-1001"},
                "patient_name": {"type": "string"},
            },
            "required": ["appointment_id", "patient_name"],
        },
    },
    {
        "name": "cancel_appointment",
        "description": "Cancel an appointment. Only call after the patient explicitly confirmed the cancellation.",
        "parameters": {
            "type": "object",
            "properties": {
                "appointment_id": {"type": "string"},
                "patient_name": {"type": "string"},
            },
            "required": ["appointment_id", "patient_name"],
        },
    },
    {
        "name": "reschedule_appointment",
        "description": "Move an appointment to a new date/time with the same doctor. Only call after check_availability for the new date AND explicit patient confirmation.",
        "parameters": {
            "type": "object",
            "properties": {
                "appointment_id": {"type": "string"},
                "patient_name": {"type": "string"},
                "new_date": {"type": "string", "description": "YYYY-MM-DD"},
                "new_time": {"type": "string", "description": "HH:MM 24-hour"},
            },
            "required": ["appointment_id", "patient_name", "new_date", "new_time"],
        },
    },
    {
        "name": "end_conversation",
        "description": "Call when the patient says goodbye or has nothing else. Say a short goodbye in the same turn.",
    },
]

WRITE_TOOLS = {"book_appointment", "cancel_appointment", "reschedule_appointment"}

_NEGATIVE = re.compile(r"\b(no|nope|nah|don'?t|do not|not yet|wait|hold on|stop|change|actually|instead)\b", re.I)
_AFFIRMATIVE = re.compile(
    r"\b(yes|yeah|yep|yup|ya|sure|ok|okay|confirm|confirmed|correct|right|go ahead|please do|"
    r"book it|do it|absolutely|definitely|sounds good|that'?s fine|perfect|alright|fine)\b",
    re.I,
)


def is_affirmative(text: str) -> bool:
    text = text or ""
    return bool(_AFFIRMATIVE.search(text)) and not _NEGATIVE.search(text)


def _slot_key(doctor_id: int, day: str) -> str:
    return f"{doctor_id}|{day}"


def execute_tool(
    db: Session, name: str, args: dict, state: dict, last_user_text: str, enforce_guards: bool = True
) -> dict[str, Any]:
    """Runs one tool call. Never raises: errors are returned to the LLM as data.

    enforce_guards=False is only used by the admin-only /api/agent/tool debug endpoint.
    """
    args = args or {}
    # Always a string: None would make the scheduling service skip the identity check.
    patient_name = str(args.get("patient_name") or "")
    try:
        if enforce_guards and name in WRITE_TOOLS and not is_affirmative(last_user_text):
            return {
                "success": False,
                "error": "confirmation_required",
                "error_message": "The patient has not explicitly confirmed. Read the details back and ask them to confirm first.",
            }

        if name == "get_doctors":
            doctors = db.scalars(select(Doctor).where(Doctor.is_active.is_(True)).order_by(Doctor.id))
            return {"success": True, "doctors": [svc.doctor_to_dict(d) for d in doctors]}

        if name == "get_clinic_information":
            return {"success": True, **CLINIC_INFO}

        if name == "check_availability":
            result = svc.check_availability(db, args.get("doctor_id"), args.get("appointment_date"))
            state.setdefault("checked", [])
            key = _slot_key(result["doctor_id"], result["date"])
            if key not in state["checked"]:
                state["checked"].append(key)
            state["doctor_requested"] = result["doctor"]
            state["requested_date"] = result["date"]
            return {"success": True, **result}

        if name == "book_appointment":
            day = svc.parse_date(args.get("appointment_date")).isoformat()
            doctor = svc.get_doctor(db, args.get("doctor_id"))
            if enforce_guards and _slot_key(doctor.id, day) not in state.get("checked", []):
                return {
                    "success": False,
                    "error": "availability_not_checked",
                    "error_message": "Call check_availability for this doctor and date before booking.",
                }
            result = svc.book_appointment(
                db,
                patient_name,
                args.get("phone_number"),
                doctor.id,
                day,
                args.get("appointment_time"),
            )
            state["patient_name"] = result["booking_details"]["patient_name"]
            return result

        if name == "get_appointment":
            appt = svc.find_appointment(db, args.get("appointment_id"), patient_name)
            state["patient_name"] = appt.patient.full_name
            return {"success": True, "appointment": svc.appointment_to_dict(appt)}

        if name == "cancel_appointment":
            result = svc.cancel_appointment(db, args.get("appointment_id"), patient_name)
            state["patient_name"] = result["appointment"]["patient_name"]
            return result

        if name == "reschedule_appointment":
            appt = svc.find_appointment(db, args.get("appointment_id"), patient_name)
            day = svc.parse_date(args.get("new_date")).isoformat()
            if enforce_guards and _slot_key(appt.doctor_id, day) not in state.get("checked", []):
                return {
                    "success": False,
                    "error": "availability_not_checked",
                    "error_message": f"Call check_availability for doctor_id {appt.doctor_id} on {day} first.",
                }
            result = svc.reschedule_appointment(
                db, args.get("appointment_id"), day, args.get("new_time"), patient_name
            )
            state["patient_name"] = result["updated_appointment_details"]["patient_name"]
            return result

        if name == "end_conversation":
            return {"success": True, "ended": True}

        return {"success": False, "error": "unknown_tool", "error_message": f"No tool named {name}."}

    except svc.SchedulingError as e:
        return {"success": False, "error": e.code, "error_message": e.message}
    except Exception:  # never leak internals to the model
        logger.exception("Agent tool %s failed", name)
        db.rollback()
        return {"success": False, "error": "internal_error", "error_message": "The system could not complete this request."}

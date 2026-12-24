"""Doctors, availability and appointment REST endpoints."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import require_admin
from ..database import get_db
from ..models import Appointment, Doctor, Patient, RecordId
from ..services import scheduling as svc

router = APIRouter(prefix="/api")

ERROR_STATUS = {"doctor_not_found": 404, "appointment_not_found": 404, "slot_taken": 409, "invalid_status": 409}


def _http(e: svc.SchedulingError) -> HTTPException:
    return HTTPException(status_code=ERROR_STATUS.get(e.code, 400), detail={"code": e.code, "message": e.message})


# ---------- doctors ----------

@router.get("/doctors")
def list_doctors(include_inactive: bool = False, db: Session = Depends(get_db)):
    q = select(Doctor).order_by(Doctor.id)
    if not include_inactive:
        q = q.where(Doctor.is_active.is_(True))
    return [svc.doctor_to_dict(d) for d in db.scalars(q)]


@router.get("/doctors/{doctor_id}")
def get_doctor(doctor_id: RecordId, db: Session = Depends(get_db)):
    try:
        return svc.doctor_to_dict(svc.get_doctor(db, doctor_id, require_active=False))
    except svc.SchedulingError as e:
        raise _http(e) from e


class DoctorUpdate(BaseModel):
    is_active: bool


@router.patch("/doctors/{doctor_id}", dependencies=[Depends(require_admin)])
def update_doctor(doctor_id: RecordId, body: DoctorUpdate, db: Session = Depends(get_db)):
    doctor = db.get(Doctor, doctor_id)
    if not doctor:
        raise HTTPException(404, "Doctor not found.")
    doctor.is_active = body.is_active
    db.commit()
    return svc.doctor_to_dict(doctor)


# ---------- availability ----------

@router.get("/availability")
def availability(doctor_id: RecordId, date: str = Query(..., description="YYYY-MM-DD"), db: Session = Depends(get_db)):
    try:
        return svc.check_availability(db, doctor_id, date)
    except svc.SchedulingError as e:
        raise _http(e) from e


# ---------- appointments (admin) ----------

class AppointmentCreate(BaseModel):
    patient_name: str = Field(min_length=2, max_length=120)
    phone_number: Optional[str] = None
    doctor_id: RecordId
    appointment_date: str
    appointment_time: str


class Reschedule(BaseModel):
    new_date: str
    new_time: str


class Cancel(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=255)


@router.get("/appointments", dependencies=[Depends(require_admin)])
def list_appointments(
    status: Optional[str] = None,
    doctor_id: Optional[RecordId] = None,
    date: Optional[str] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
):
    q = select(Appointment).join(Patient).order_by(Appointment.appointment_date.desc(), Appointment.appointment_time.desc())
    if status:
        q = q.where(Appointment.status == status)
    if doctor_id:
        q = q.where(Appointment.doctor_id == doctor_id)
    if date:
        try:
            q = q.where(Appointment.appointment_date == svc.parse_date(date))
        except svc.SchedulingError as e:
            raise _http(e) from e
    if search:
        q = q.where(Patient.full_name.icontains(search, autoescape=True))
    return [svc.appointment_to_dict(a) for a in db.scalars(q).unique()]


@router.get("/appointments/{appointment_id}", dependencies=[Depends(require_admin)])
def get_appointment(appointment_id: str, db: Session = Depends(get_db)):
    try:
        return svc.appointment_to_dict(svc.find_appointment(db, appointment_id))
    except svc.SchedulingError as e:
        raise _http(e) from e


@router.post("/appointments", status_code=201, dependencies=[Depends(require_admin)])
def create_appointment(body: AppointmentCreate, db: Session = Depends(get_db)):
    try:
        return svc.book_appointment(db, body.patient_name, body.phone_number, body.doctor_id,
                                    body.appointment_date, body.appointment_time)
    except svc.SchedulingError as e:
        raise _http(e) from e


@router.post("/appointments/{appointment_id}/cancel", dependencies=[Depends(require_admin)])
def cancel(appointment_id: str, body: Cancel | None = None, db: Session = Depends(get_db)):
    try:
        return svc.cancel_appointment(db, appointment_id, reason=(body.reason if body else None) or "Cancelled by admin")
    except svc.SchedulingError as e:
        raise _http(e) from e


@router.post("/appointments/{appointment_id}/reschedule", dependencies=[Depends(require_admin)])
def reschedule(appointment_id: str, body: Reschedule, db: Session = Depends(get_db)):
    try:
        return svc.reschedule_appointment(db, appointment_id, body.new_date, body.new_time)
    except svc.SchedulingError as e:
        raise _http(e) from e

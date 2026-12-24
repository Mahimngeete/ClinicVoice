"""Fictional demo data. All names are made up."""
from datetime import time

from sqlalchemy import select

from .database import Base, SessionLocal, engine
from .models import Doctor

CLINIC_INFO = {
    "name": "ClinicVoice Demo Clinic",
    "address": "221 Demo Health Street, Sector 5, Example City (fictional address)",
    "phone": "+91 00000 00000 (demo)",
    "opening_hours": {
        "Monday-Saturday": "9:00 AM - 6:00 PM",
        "Sunday": "Closed",
    },
    "lunch_break": "1:00 PM - 2:00 PM",
    "services": ["General consultation", "Dental care", "Dermatology"],
}

DEMO_DOCTORS = [
    dict(
        name="Dr. Ananya Sharma",
        specialization="General Physician",
        available_days=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
        start_time=time(9, 0),
        end_time=time(17, 0),
        slot_duration_minutes=30,
    ),
    dict(
        name="Dr. Rahul Mehta",
        specialization="Dentist",
        available_days=["Mon", "Tue", "Wed", "Thu", "Fri"],
        start_time=time(10, 0),
        end_time=time(18, 0),
        slot_duration_minutes=30,
    ),
    dict(
        name="Dr. Priya Verma",
        specialization="Dermatologist",
        available_days=["Tue", "Thu", "Sat"],
        start_time=time(11, 0),
        end_time=time(16, 0),
        slot_duration_minutes=20,
    ),
]


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        if db.scalar(select(Doctor.id).limit(1)) is None:
            for d in DEMO_DOCTORS:
                db.add(Doctor(**d, break_start=time(13, 0), break_end=time(14, 0), is_active=True))
            db.commit()


if __name__ == "__main__":
    init_db()
    print("Database initialised.")

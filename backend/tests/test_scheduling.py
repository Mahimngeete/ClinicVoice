import threading
from datetime import datetime

import pytest

from app.database import SessionLocal
from app.services import scheduling as svc

# Fixed clock: Monday 21 Dec 2026, 08:00. Dr. Sharma (id 1) works Mon-Sat 9-17, 30 min, lunch 13-14.
NOW = datetime(2026, 12, 21, 8, 0)
MON = "2026-12-21"
TUE = "2026-12-22"
SUN = "2026-12-27"


def book(db, t="10:00", day=MON, doctor=1, name="Alex Johnson", now=NOW):
    return svc.book_appointment(db, name, None, doctor, day, t, now=now)


def test_slots_respect_hours_and_lunch(db):
    r = svc.check_availability(db, 1, MON, now=NOW)
    assert r["status"] == "available"
    assert r["available_slots"][0] == "09:00"
    assert r["available_slots"][-1] == "16:30"
    assert "13:00" not in r["available_slots"] and "13:30" not in r["available_slots"]
    assert len(r["available_slots"]) == 14  # 16 half-hours minus 2 lunch slots


def test_non_working_day_suggests_alternatives(db):
    r = svc.check_availability(db, 1, SUN, now=NOW)
    assert r["status"] == "doctor_not_working"
    assert r["available_slots"] == []
    assert r["next_available_days"][0]["date"] == "2026-12-28"


def test_past_slots_today_excluded(db):
    r = svc.check_availability(db, 1, MON, now=datetime(2026, 12, 21, 11, 10))
    assert r["available_slots"][0] == "11:30"


def test_past_date_rejected(db):
    with pytest.raises(svc.SchedulingError) as e:
        svc.check_availability(db, 1, "2026-12-20", now=NOW)
    assert e.value.code == "date_in_past"


def test_booking_removes_slot_and_returns_id(db):
    r = book(db)
    assert r["success"] and r["appointment_id"].startswith("CV-")
    avail = svc.check_availability(db, 1, MON, now=NOW)
    assert "10:00" not in avail["available_slots"]
    assert "10:00" in avail["unavailable_slots"]


def test_double_booking_rejected(db):
    book(db)
    with pytest.raises(svc.SchedulingError) as e:
        book(db, name="Someone Else")
    assert e.value.code == "slot_taken"


def test_invalid_slot_and_lunch_rejected(db):
    for bad in ["10:15", "13:00", "08:30", "17:00"]:
        with pytest.raises(svc.SchedulingError) as e:
            book(db, t=bad)
        assert e.value.code == "invalid_slot", bad


def test_time_formats_accepted(db):
    assert book(db, t="2:30 PM")["booking_details"]["appointment_time"] == "14:30"
    assert book(db, t="9 am")["booking_details"]["appointment_time"] == "09:00"


def test_inactive_doctor_rejected(db):
    db.get(svc.Doctor, 1).is_active = False
    db.commit()
    with pytest.raises(svc.SchedulingError) as e:
        book(db)
    assert e.value.code == "doctor_inactive"


def test_missing_name_rejected(db):
    with pytest.raises(svc.SchedulingError) as e:
        book(db, name="  ")
    assert e.value.code == "missing_name"


def test_cancel_releases_slot_and_requires_matching_name(db):
    appt_id = book(db)["appointment_id"]
    with pytest.raises(svc.SchedulingError) as e:
        svc.cancel_appointment(db, appt_id, "Wrong Person")
    assert e.value.code == "appointment_not_found"

    r = svc.cancel_appointment(db, appt_id, "alex johnson")
    assert r["cancellation_status"] == "cancelled"
    # The slot can be booked again.
    assert book(db, name="New Patient")["success"]
    with pytest.raises(svc.SchedulingError) as e:
        svc.cancel_appointment(db, appt_id, "Alex Johnson")
    assert e.value.code == "invalid_status"


def test_reschedule_moves_slot(db):
    appt_id = book(db)["appointment_id"]
    r = svc.reschedule_appointment(db, appt_id, TUE, "11:00", "Alex Johnson", now=NOW)
    assert r["updated_appointment_details"]["appointment_date"] == TUE
    assert "10:00" in svc.check_availability(db, 1, MON, now=NOW)["available_slots"]
    assert "11:00" not in svc.check_availability(db, 1, TUE, now=NOW)["available_slots"]


def test_reschedule_into_taken_slot_rejected(db):
    first = book(db)["appointment_id"]
    book(db, t="11:00", name="Other Person")
    with pytest.raises(svc.SchedulingError) as e:
        svc.reschedule_appointment(db, first, MON, "11:00", "Alex Johnson", now=NOW)
    assert e.value.code == "slot_taken"


def test_appointment_id_parsing():
    assert svc.parse_appointment_id("CV-1001") == 1
    assert svc.parse_appointment_id("cv 1023") == 23
    assert svc.parse_appointment_id("nonsense") is None


def test_concurrent_bookings_only_one_succeeds():
    """20 threads race for the same slot; the unique index must let exactly one win."""
    n = 20
    barrier = threading.Barrier(n)
    results = []

    def worker(i):
        s = SessionLocal()
        try:
            barrier.wait()
            svc.book_appointment(s, f"Patient {i}", None, 1, MON, "10:00", now=NOW)
            results.append("ok")
        except svc.SchedulingError as e:
            results.append(e.code)
        finally:
            s.close()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count("ok") == 1
    assert all(r == "slot_taken" for r in results if r != "ok")

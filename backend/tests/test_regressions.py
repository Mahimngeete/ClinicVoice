"""One test per bug fixed after the first release, so none of them can come back."""
import pytest
from helpers import FakeLLM, call, next_weekday, say, start, text
from sqlalchemy import text as sql

from app import auth
from app.agent.llm import LLMError, set_llm
from app.agent.tools import execute_tool
from app.database import SessionLocal
from app.services import scheduling as svc


def book(db, name="Alex Johnson"):
    return svc.book_appointment(db, name, None, 1, next_weekday(0), "10:00")["appointment_id"]


def booking_script(day, *after):
    return [
        call("check_availability", doctor_id=1, appointment_date=day),
        text("Shall I book it?"),
        call("book_appointment", patient_name="Alex Johnson", doctor_id=1, appointment_date=day, appointment_time="10:00"),
        *after,
    ]


class FailsWhenScriptEnds(FakeLLM):
    def generate(self, *args, **kwargs):
        if not self.script:
            raise LLMError("model-x: HTTP 503: internal provider detail")
        return super().generate(*args, **kwargs)


# ---------- privacy and security ----------

@pytest.mark.parametrize("args", [{"patient_name": None}, {"patient_name": ""}, {}])
@pytest.mark.parametrize("tool", ["get_appointment", "cancel_appointment", "reschedule_appointment"])
def test_missing_name_never_skips_identity_check(db, tool, args):
    appt_id = book(db)
    r = execute_tool(db, tool, {"appointment_id": appt_id, **args}, {}, "yes")
    assert r["error"] == "appointment_not_found"


def test_wrong_name_and_wrong_id_look_the_same(db):
    real = book(db)
    messages = {
        execute_tool(db, "get_appointment", {"appointment_id": i, "patient_name": "Someone Else"}, {}, "")[
            "error_message"].replace(i, "<id>")
        for i in (real, "CV-9999")
    }
    assert len(messages) == 1


def test_llm_error_details_stay_out_of_patient_response(client, admin):
    set_llm(FailsWhenScriptEnds([]))
    conv = start(client)
    assert say(client, conv, "hello")["error"] == "llm_unavailable"
    events = client.get(f"/api/conversations/{conv['conversation_id']}", headers=admin).json()["events"]
    assert "503" in next(e for e in events if e["event_type"] == "error")["metadata"]["detail"]


def test_repeated_wrong_passwords_are_throttled(client, monkeypatch):
    monkeypatch.setattr(auth, "_failed_logins", {})
    for _ in range(auth.MAX_FAILED_LOGINS):
        assert client.post("/api/admin/login", json={"password": "nope"}).status_code == 401
    assert client.post("/api/admin/login", json={"password": "test-pass"}).status_code == 429
    monkeypatch.setattr(auth, "FAILED_LOGIN_WINDOW_SECONDS", 0)
    assert client.post("/api/admin/login", json={"password": "test-pass"}).status_code == 200


# ---------- agent ----------

@pytest.mark.parametrize("llm", [
    lambda day: FailsWhenScriptEnds(booking_script(day)),  # LLM goes down after the booking
    lambda day: FakeLLM(booking_script(day, [])),  # LLM returns an empty reply after the booking
    lambda day: FakeLLM(booking_script(day)[:-1] + [booking_script(day)[-1] + call("end_conversation")]),
])
def test_completed_booking_is_confirmed_without_llm_reply(client, llm):
    set_llm(llm(next_weekday(0)))
    conv = start(client)
    say(client, conv, "Dr Sharma on Monday at 10 for Alex Johnson")
    r = say(client, conv, "yes")
    assert r["error"] is None
    assert r["booking"]["appointment_id"] in r["reply"]
    assert "is booked for" in r["reply"]


def test_events_survive_losing_a_booking_race(client, admin, db, monkeypatch):
    set_llm(FakeLLM(booking_script(next_weekday(0), text("That slot was just taken."))))
    conv = start(client)
    say(client, conv, "Dr Sharma on Monday at 10")
    book(db, "Faster Patient")
    monkeypatch.setattr(svc, "_validate_slot", lambda *a, **k: None)  # both passed validation; the index decides
    r = say(client, conv, "yes")
    assert r["tool_calls"][0]["result"]["error"] == "slot_taken"
    events = client.get(f"/api/conversations/{conv['conversation_id']}", headers=admin).json()["events"]
    assert [e["event_type"] for e in events].count("llm") == 4


def test_database_stays_writable_during_summary(client):
    class WritesDuringSummary(FakeLLM):
        def generate(self, system, contents, tools=None, json_mode=False):
            if json_mode:
                with SessionLocal() as other:
                    other.execute(sql("PRAGMA busy_timeout=200"))
                    other.execute(sql("UPDATE doctors SET is_active = 1"))
                    other.commit()
            return super().generate(system, contents, tools, json_mode)

    set_llm(WritesDuringSummary([text("Hi there.")]))
    conv = start(client)
    say(client, conv, "hello")
    ended = client.post(f"/api/conversations/{conv['conversation_id']}/end", json={"session_id": conv["session_id"]})
    assert ended.json()["summary"]["narrative"] == "Test summary."


# ---------- input handling ----------

def test_non_latin_names_work(db):
    appt_id = book(db, "प्रिया शर्मा")
    with pytest.raises(svc.SchedulingError):
        svc.find_appointment(db, appt_id, "प्रेम शर्मा")
    assert svc.find_appointment(db, appt_id, "प्रिया शर्मा")


@pytest.mark.parametrize("body", [{"text": "   "}, {"text": "hi", "client_timing": {"stt_ms": "abc"}}])
def test_bad_message_is_rejected_cleanly(client, body):
    conv = start(client)
    r = client.post(f"/api/conversations/{conv['conversation_id']}/messages", json={"session_id": conv["session_id"], **body})
    assert r.status_code == 422


def test_oversized_ids_do_not_crash(client, admin):
    huge = "9" * 40
    assert client.get(f"/api/doctors/{huge}").status_code == 422
    assert client.get(f"/api/appointments/{huge}", headers=admin).status_code == 404


def test_search_treats_wildcards_literally(client, admin, db):
    book(db)

    def search(q):
        return client.get("/api/appointments", params={"search": q}, headers=admin).json()

    assert len(search("alex")) == 1
    assert search("%") == []


def test_browser_timings_are_clamped(client, admin):
    set_llm(FakeLLM([text("Hi.")]))
    conv = start(client)
    url = f"/api/conversations/{conv['conversation_id']}"
    client.post(f"{url}/messages", json={"session_id": conv["session_id"], "text": "hi", "client_timing": {"stt_ms": -5}})
    r = client.post(f"{url}/events", json={"session_id": conv["session_id"], "events": [
        {"event_type": "tts", "latency_ms": 10**9, "metadata": {"provider": "speech_synthesis", "junk": "x"}},
        {"event_type": "not_allowed", "latency_ms": 1}]})
    assert r.status_code == 204
    events = {e["event_type"]: e for e in client.get(url, headers=admin).json()["events"]}
    assert events["stt"]["latency_ms"] == 0
    assert events["tts"]["latency_ms"] == 300_000
    assert events["tts"]["metadata"] == {"source": "browser", "provider": "speech_synthesis"}
    assert "not_allowed" not in events

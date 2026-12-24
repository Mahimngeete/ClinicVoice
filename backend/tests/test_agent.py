"""Agent orchestration tests with a scripted fake LLM (no network)."""
from helpers import FakeLLM, call, next_weekday, say, start, text

from app.agent.llm import LLMError, set_llm
from app.agent.tools import is_affirmative


def test_affirmative_detection():
    assert is_affirmative("Yes please book it")
    assert is_affirmative("okay")
    assert not is_affirmative("No, change it to 11")
    assert not is_affirmative("Book Dr Mehta tomorrow please")


def test_full_booking_flow(client, admin):
    day = next_weekday(0)
    set_llm(FakeLLM([
        call("check_availability", doctor_id=1, appointment_date=day),
        text("I have 10:00 AM free. Shall I book it for Alex Johnson?"),
        call("book_appointment", patient_name="Alex Johnson", doctor_id=1, appointment_date=day, appointment_time="10:00"),
        text("Your appointment is booked."),
    ]))
    conv = start(client)
    r1 = say(client, conv, "I need Dr Sharma on Monday at 10, I'm Alex Johnson")
    assert r1["tool_calls"][0]["result"]["status"] == "available"
    r2 = say(client, conv, "Yes, book it")
    assert r2["booking"]["success"]
    appt_id = r2["booking"]["appointment_id"]

    ended = client.post(f"/api/conversations/{conv['conversation_id']}/end",
                        json={"session_id": conv["session_id"]}).json()
    assert ended["outcome"] == "booked"
    assert ended["summary"]["appointment_id"] == appt_id
    assert ended["summary"]["patient_name"] == "Alex Johnson"

    appts = client.get("/api/appointments", headers=admin).json()
    assert [a["appointment_id"] for a in appts] == [appt_id]


def test_booking_blocked_without_confirmation(client):
    day = next_weekday(0)
    set_llm(FakeLLM([
        call("check_availability", doctor_id=1, appointment_date=day),
        call("book_appointment", patient_name="Alex Johnson", doctor_id=1, appointment_date=day, appointment_time="10:00"),
        text("Shall I book it?"),
    ]))
    conv = start(client)
    r = say(client, conv, "Book Dr Sharma Monday 10am for Alex Johnson")
    assert r["booking"] is None
    assert r["tool_calls"][1]["result"]["error"] == "confirmation_required"


def test_booking_blocked_without_availability_check(client):
    day = next_weekday(0)
    set_llm(FakeLLM([
        call("book_appointment", patient_name="Alex Johnson", doctor_id=1, appointment_date=day, appointment_time="10:00"),
        text("Let me check first."),
    ]))
    conv = start(client)
    r = say(client, conv, "yes")
    assert r["tool_calls"][0]["result"]["error"] == "availability_not_checked"
    assert r["booking"] is None


def test_llm_failure_returns_safe_reply(client):
    class Broken:
        def generate(self, *a, **k):
            raise LLMError("HTTP 429")

    set_llm(Broken())
    conv = start(client)
    r = say(client, conv, "hello")
    assert "couldn't complete" in r["reply"]
    assert r["error"]


def test_admin_endpoints_require_auth(client):
    assert client.get("/api/appointments").status_code == 401
    assert client.get("/api/conversations").status_code == 401
    assert client.post("/api/admin/login", json={"password": "nope"}).status_code == 401


def test_patient_can_delete_own_conversation(client, admin):
    conv = start(client)
    cid = conv["conversation_id"]
    assert client.delete(f"/api/conversations/{cid}?session_id=wrong").status_code == 404
    assert client.delete(f"/api/conversations/{cid}?session_id={conv['session_id']}").status_code == 204
    assert client.get(f"/api/conversations/{cid}", headers=admin).status_code == 404

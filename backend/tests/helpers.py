"""Shared by the agent tests: a scripted fake LLM and small API shortcuts."""
from datetime import timedelta

from app.agent.llm import LLMResponse
from app.config import now_local


def next_weekday(weekday: int) -> str:
    d = now_local().date() + timedelta(days=1)
    while d.weekday() != weekday:
        d += timedelta(days=1)
    return d.isoformat()


class FakeLLM:
    """Plays back a list of responses. Each item is a list of parts."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def generate(self, system, contents, tools=None, json_mode=False):
        self.calls.append(contents)
        if json_mode:
            return LLMResponse(parts=[{"text": '{"narrative": "Test summary.", "unresolved_requests": []}'}])
        return LLMResponse(parts=self.script.pop(0), latency_ms=5)


def call(name, **args):
    return [{"functionCall": {"name": name, "args": args}}]


def text(t):
    return [{"text": t}]


def start(client):
    return client.post("/api/conversations").json()


def say(client, conv, msg):
    r = client.post(f"/api/conversations/{conv['conversation_id']}/messages",
                    json={"session_id": conv["session_id"], "text": msg})
    assert r.status_code == 200, r.text
    return r.json()

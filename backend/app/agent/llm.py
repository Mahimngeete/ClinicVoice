"""LLM provider abstraction. Only Gemini is implemented; add another class with
the same `generate` signature to swap providers.

History uses Gemini's native `contents` format:
  {"role": "user"|"model", "parts": [{"text": ...} | {"functionCall": ...} | {"functionResponse": ...}]}
"""
import time
from dataclasses import dataclass, field

import httpx

from ..config import settings


class LLMError(Exception):
    pass


@dataclass
class LLMResponse:
    parts: list  # raw parts, stored back into history verbatim (keeps thought signatures intact)
    usage: dict = field(default_factory=dict)
    latency_ms: int = 0
    model: str = ""
    fallback_errors: list = field(default_factory=list)  # why earlier models were skipped

    @property
    def text(self) -> str:
        return " ".join(p["text"] for p in self.parts if "text" in p and not p.get("thought")).strip()

    @property
    def function_calls(self) -> list[dict]:
        return [p["functionCall"] for p in self.parts if "functionCall" in p]


def _error_message(r: httpx.Response) -> str:
    try:
        return r.json()["error"]["message"][:200]
    except Exception:
        return r.text[:200]


class GeminiProvider:
    BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(self, api_key: str, model: str, fallback_models: list[str] | None = None, timeout: float = 8.0):
        self.api_key, self.model = api_key, model
        self.fallback_models = [m for m in (fallback_models or []) if m != model]
        self.client = httpx.Client(timeout=httpx.Timeout(timeout, connect=5.0))

    def generate(self, system: str, contents: list, tools: list | None = None, json_mode: bool = False) -> LLMResponse:
        if not self.api_key:
            raise LLMError("GEMINI_API_KEY is not configured.")
        body: dict = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": contents,
            "generationConfig": {"temperature": 0.3},
        }
        if tools:
            body["tools"] = [{"functionDeclarations": tools}]
            body["toolConfig"] = {"functionCallingConfig": {"mode": "AUTO"}}
        if json_mode:
            body["generationConfig"]["responseMimeType"] = "application/json"

        start = time.perf_counter()
        errors = []
        # Try the main model, then each fallback. A retired (404), overloaded (503)
        # or rate-limited (429) model moves straight on; brief 5xx glitches get one retry.
        for model in [self.model, *self.fallback_models]:
            url = f"{self.BASE_URL}/{model}:generateContent"
            for attempt in range(2):
                try:
                    r = self.client.post(url, json=body, headers={"x-goog-api-key": self.api_key})
                except httpx.HTTPError as e:
                    errors.append(f"{model}: network error {type(e).__name__}")
                    break
                if r.status_code == 200:
                    data = r.json()
                    candidates = data.get("candidates") or []
                    if not candidates:
                        raise LLMError(f"No candidates returned ({data.get('promptFeedback', {})}).")
                    parts = (candidates[0].get("content") or {}).get("parts") or []
                    return LLMResponse(
                        parts=parts,
                        usage=data.get("usageMetadata", {}),
                        latency_ms=int((time.perf_counter() - start) * 1000),
                        model=model,
                        fallback_errors=errors,
                    )
                errors.append(f"{model}: HTTP {r.status_code}: {_error_message(r)}")
                if r.status_code in (404, 429, 503):
                    break  # next model
                if r.status_code in (500, 502, 504) and attempt == 0:
                    time.sleep(0.8)
                    continue
                # Other 4xx means the request itself is wrong; another model won't help.
                raise LLMError(errors[-1])
        raise LLMError(" | ".join(errors) or "LLM request failed.")


_provider = None


def get_llm() -> GeminiProvider:
    global _provider
    if _provider is None:
        _provider = GeminiProvider(settings.gemini_api_key, settings.gemini_model, settings.gemini_fallback_models)
    return _provider


def set_llm(provider) -> None:
    """Used by tests to inject a fake provider."""
    global _provider
    _provider = provider

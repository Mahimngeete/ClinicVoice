"""Minimal admin auth: one password from .env -> HMAC-signed, expiring bearer token."""
import base64
import hashlib
import hmac
import json
import secrets
import time

from fastapi import Header, HTTPException

from .config import settings

TOKEN_TTL_SECONDS = 12 * 3600
MAX_FAILED_LOGINS = 5
FAILED_LOGIN_WINDOW_SECONDS = 60

_failed_logins: dict[str, list[float]] = {}  # client address -> recent failure times (per process)
_secret = (settings.secret_key or secrets.token_hex(32)).encode()


def _sign(payload: bytes) -> str:
    return hmac.new(_secret, payload, hashlib.sha256).hexdigest()


def check_password(password: str) -> bool:
    if not settings.admin_password:
        return False
    return hmac.compare_digest(password.encode(), settings.admin_password.encode())


def login_blocked(client: str) -> bool:
    """True once a client has too many recent wrong passwords."""
    cutoff = time.monotonic() - FAILED_LOGIN_WINDOW_SECONDS
    recent = [t for t in _failed_logins.get(client, []) if t > cutoff]
    if recent:
        _failed_logins[client] = recent
    else:
        _failed_logins.pop(client, None)
    return len(recent) >= MAX_FAILED_LOGINS


def record_failed_login(client: str) -> None:
    _failed_logins.setdefault(client, []).append(time.monotonic())


def create_token() -> str:
    payload = base64.urlsafe_b64encode(json.dumps({"exp": int(time.time()) + TOKEN_TTL_SECONDS}).encode())
    return f"{payload.decode()}.{_sign(payload)}"


def verify_token(token: str) -> bool:
    try:
        payload, sig = token.split(".", 1)
        if not hmac.compare_digest(sig, _sign(payload.encode())):
            return False
        return json.loads(base64.urlsafe_b64decode(payload))["exp"] > time.time()
    except Exception:
        return False


def require_admin(authorization: str = Header(default="")) -> None:
    token = authorization.removeprefix("Bearer ").strip()
    if not token or not verify_token(token):
        raise HTTPException(status_code=401, detail="Admin login required.")

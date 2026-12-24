"""Admin login."""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from ..auth import check_password, create_token, login_blocked, record_failed_login
from ..config import settings

router = APIRouter(prefix="/api/admin")


class Login(BaseModel):
    password: str


@router.post("/login")
def login(body: Login, request: Request):
    if not settings.admin_password:
        raise HTTPException(503, "ADMIN_PASSWORD is not set in backend/.env.")
    client = request.client.host if request.client else "unknown"
    if login_blocked(client):
        raise HTTPException(429, "Too many failed attempts. Please wait a minute and try again.")
    if not check_password(body.password):
        record_failed_login(client)
        raise HTTPException(401, "Incorrect password.")
    return {"token": create_token()}

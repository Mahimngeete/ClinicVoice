import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")


def _database_url() -> str:
    url = os.getenv("DATABASE_URL", "sqlite:///./clinicvoice.db")
    # Resolve relative SQLite paths against backend/ so the cwd doesn't matter.
    if url.startswith("sqlite:///./"):
        url = f"sqlite:///{(BACKEND_DIR / url.removeprefix('sqlite:///./')).as_posix()}"
    return url


class Settings:
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
    gemini_fallback_models: list[str] = [
        m.strip() for m in os.getenv("GEMINI_FALLBACK_MODELS", "").split(",") if m.strip()
    ]
    admin_password: str = os.getenv("ADMIN_PASSWORD", "")
    secret_key: str = os.getenv("SECRET_KEY", "")
    database_url: str = _database_url()
    frontend_origin: str = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")
    timezone: str = os.getenv("CLINIC_TIMEZONE", "Asia/Kolkata")


settings = Settings()
CLINIC_TZ = ZoneInfo(settings.timezone)


def now_local() -> datetime:
    """Current wall-clock time in the clinic timezone (naive, for DB storage)."""
    return datetime.now(CLINIC_TZ).replace(tzinfo=None)

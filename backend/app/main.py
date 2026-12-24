from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .routers import admin, conversations, metrics, scheduling
from .seed import init_db


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="ClinicVoice API", version="1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(admin.router)
app.include_router(scheduling.router)
app.include_router(conversations.router)
app.include_router(metrics.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "llm_configured": bool(settings.gemini_api_key), "model": settings.gemini_model}

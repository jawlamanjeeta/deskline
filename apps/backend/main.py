"""Development API for the Deskline browser playground."""

import asyncio
import os
from contextlib import asynccontextmanager, suppress
from datetime import timedelta
from pathlib import Path
from typing import Literal
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from livekit import api
from pydantic import BaseModel

from apps.backend.accounts import Account, engine_for, router as account_router
from apps.backend.analytics_api import router as analytics_router
from apps.backend.appointment_api import router as appointment_router
from apps.backend.appointments import business_for_account
from apps.backend.conversation_api import router as conversation_router
from apps.backend.database import make_engine
from apps.backend.knowledge_api import router as knowledge_router
from apps.backend.settings_api import router as settings_router
from apps.backend.transcript_retention import run_transcript_retention
from apps.backend.voice_scope import ROOM_PREFIX, issue_voice_scope
from apps.backend.voice_status import router as voice_status_router
from apps.backend.workspace_api import router as workspace_router

load_dotenv(Path(__file__).resolve().parents[2] / ".env")


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.appointment_engine = make_engine() if os.getenv("DATABASE_URL", "").strip() else None
    engine = app.state.appointment_engine
    retention = asyncio.create_task(run_transcript_retention(engine)) if engine is not None else None
    calendar = None
    if engine is not None and os.getenv("DESKLINE_CALENDAR_BACKGROUND") == "1":
        from apps.backend.calendar_sync import run_background

        calendar = asyncio.create_task(run_background())
    try:
        yield
    finally:
        for task in (retention, calendar):
            if task is not None:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
        if engine is not None:
            await engine.dispose()


app = FastAPI(title="Deskline API", lifespan=lifespan)
app.include_router(account_router)
app.include_router(analytics_router)
app.include_router(appointment_router)
app.include_router(workspace_router)
app.include_router(conversation_router)
app.include_router(knowledge_router)
app.include_router(settings_router)
app.include_router(voice_status_router)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    if request.url.path.startswith("/api/auth/"):
        return JSONResponse(status_code=422, content={"detail": "Check the account details and try again."})
    return await request_validation_exception_handler(request, exc)


class VoiceToken(BaseModel):
    server_url: str
    participant_token: str


class WorkspaceCall(BaseModel):
    save_transcript: Literal[True]


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/voice/token", response_model=VoiceToken)
async def voice_token(request: Request, response: Response) -> VoiceToken:
    media_type = request.headers.get("content-type", "").split(";", 1)[0].lower()
    if media_type != "application/json":
        raise HTTPException(status_code=415, detail="Send an application/json request.")

    return make_voice_token(response)


@app.post("/api/voice/workspace-token", response_model=VoiceToken)
async def workspace_voice_token(body: WorkspaceCall, request: Request, response: Response, account: Account) -> VoiceToken:
    async with engine_for(request).connect() as conn:
        business = await business_for_account(conn, account.id)
    if business is None:
        raise HTTPException(403, "Set up your business first.")
    return make_voice_token(response, business.slug)


def make_voice_token(response: Response, business: str | None = None) -> VoiceToken:
    url = os.getenv("LIVEKIT_URL", "").strip()
    key = os.getenv("LIVEKIT_API_KEY", "").strip()
    secret = os.getenv("LIVEKIT_API_SECRET", "").strip()
    if not all((url, key, secret)):
        raise HTTPException(status_code=503, detail="Configure LiveKit in the server .env file.")
    if not url.startswith("wss://"):
        raise HTTPException(status_code=503, detail="LIVEKIT_URL must be a wss:// project URL.")

    session_id = uuid4().hex
    room = f"{ROOM_PREFIX if business is not None else 'deskline-'}{session_id}"
    dispatch = api.RoomAgentDispatch(agent_name="deskline")
    if business is not None:
        worker_key = os.getenv("DESKLINE_APPOINTMENT_API_KEY", "").strip()
        if len(worker_key.encode()) < 32:
            raise HTTPException(503, "Configure a workspace voice service key of at least 32 bytes.")
        dispatch.metadata = issue_voice_scope(worker_key, room, business)
    token = (
        api.AccessToken(key, secret)
        .with_identity(f"caller-{session_id}")
        .with_ttl(timedelta(minutes=5))
        .with_grants(
            api.VideoGrants(
                room_join=True,
                room=room,
                can_publish=True,
                can_publish_sources=["microphone"],
                can_subscribe=True,
                can_publish_data=False,
            )
        )
        .with_room_config(
            api.RoomConfiguration(agents=[dispatch])
        )
        .to_jwt()
    )
    response.headers["Cache-Control"] = "no-store"
    return VoiceToken(server_url=url, participant_token=token)

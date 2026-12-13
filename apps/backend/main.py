"""Development API for the Deskline browser playground."""

import os
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Response
from livekit import api
from pydantic import BaseModel

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

app = FastAPI(title="Deskline API")


class VoiceToken(BaseModel):
    server_url: str
    participant_token: str


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/voice/token", response_model=VoiceToken)
async def voice_token(request: Request, response: Response) -> VoiceToken:
    media_type = request.headers.get("content-type", "").split(";", 1)[0].lower()
    if media_type != "application/json":
        raise HTTPException(status_code=415, detail="Send an application/json request.")

    url = os.getenv("LIVEKIT_URL", "").strip()
    key = os.getenv("LIVEKIT_API_KEY", "").strip()
    secret = os.getenv("LIVEKIT_API_SECRET", "").strip()
    if not all((url, key, secret)):
        raise HTTPException(status_code=503, detail="Configure LiveKit in the server .env file.")
    if not url.startswith("wss://"):
        raise HTTPException(status_code=503, detail="LIVEKIT_URL must be a wss:// project URL.")

    session_id = uuid4().hex
    room = f"deskline-{session_id}"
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
            api.RoomConfiguration(agents=[api.RoomAgentDispatch(agent_name="deskline")])
        )
        .to_jwt()
    )
    response.headers["Cache-Control"] = "no-store"
    return VoiceToken(server_url=url, participant_token=token)

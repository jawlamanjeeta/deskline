"""Expose the LiveKit worker health signal to authenticated operators."""

import asyncio
import os
from datetime import UTC, datetime

from fastapi import APIRouter, Response
from httpx2 import AsyncClient, InvalidURL, RequestError

from apps.backend.accounts import Account

router = APIRouter(prefix="/api/voice", tags=["voice"])


async def worker_status() -> str:
    address = os.getenv("DESKLINE_VOICE_HEALTH_URL", "http://127.0.0.1:8081/").strip()
    if not address:
        return "unchecked"
    try:
        async with asyncio.timeout(1.5), AsyncClient(trust_env=False, follow_redirects=False) as client:
            async with client.stream("GET", address) as result:
                return {200: "healthy", 503: "unhealthy"}.get(result.status_code, "unchecked")
    except InvalidURL:
        return "unchecked"
    except (TimeoutError, RequestError):
        return "unreachable"


@router.get("/status")
async def voice_status(response: Response, account: Account):
    response.headers["Cache-Control"] = "no-store"
    status = await worker_status()
    return {"status": status, "checked_at": datetime.now(UTC) if status != "unchecked" else None}

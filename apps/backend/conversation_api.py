"""Read workspace call history and accept final snapshots from scoped voice jobs."""

import os
import secrets
from typing import Annotated, Literal
from uuid import UUID

import jwt
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import text

from apps.backend.accounts import Account, bearer, engine_for
from apps.backend.appointments import business_for_account
from apps.backend.voice_scope import HEADER, ROOM_PREFIX, verify_voice_scope

router = APIRouter(prefix="/api", tags=["conversations"])
PAGE_SIZE = 25


class TranscriptMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recorded_at: AwareDatetime
    role: Literal["user", "assistant"]
    content: Annotated[str, StringConstraints(min_length=1, max_length=4096)]
    interrupted: bool


class ToolActivity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recorded_at: AwareDatetime
    name: Annotated[str, StringConstraints(pattern=r"^[a-z_]{1,64}$")]
    status: Literal["finished", "failed"]


class ConversationSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    started_at: AwareDatetime
    ended_at: AwareDatetime
    status: Literal["completed", "failed", "interrupted"]
    transcript_truncated: bool
    tool_log_truncated: bool
    messages: list[TranscriptMessage] = Field(max_length=500)
    tools: list[ToolActivity] = Field(max_length=500)
    reply_latencies_ms: list[Annotated[int, Field(strict=True, ge=0, le=3600000)]] = Field(default_factory=list, max_length=500)

    @model_validator(mode="after")
    def validate_times(self):
        if self.ended_at < self.started_at:
            raise ValueError("Call end must follow its start.")
        return self


@router.put("/internal/conversations/{call_id}", status_code=204)
async def save_conversation(
    call_id: UUID, snapshot: ConversationSnapshot, request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
):
    key = os.getenv("DESKLINE_APPOINTMENT_API_KEY", "").strip()
    if len(key.encode()) < 32 or not credentials or not secrets.compare_digest(key.encode(), credentials.credentials.encode()):
        raise HTTPException(401, "Workspace voice credentials are invalid.")
    try:
        slug = verify_voice_scope(request.headers.get(HEADER, ""), key,
                                 room=f"{ROOM_PREFIX}{call_id.hex}", require_transcript_consent=True)
    except jwt.InvalidTokenError as exc:
        raise HTTPException(401, "Workspace voice scope is invalid.") from exc

    async with engine_for(request).begin() as conn:
        inserted = await conn.execute(text("""
            INSERT INTO conversations (id, business_id, started_at, ended_at, status, transcript_truncated, tool_log_truncated)
            SELECT :id, id, :started_at, :ended_at, :status, :transcript_truncated, :tool_log_truncated
            FROM businesses WHERE slug=:slug
            ON CONFLICT (id) DO NOTHING RETURNING id
        """), {"id": call_id, "slug": slug, **snapshot.model_dump(exclude={"messages", "tools", "reply_latencies_ms"})})
        if inserted.scalar_one_or_none() is None:
            existing = await conn.execute(text("""
                SELECT c.id FROM conversations c JOIN businesses b ON b.id=c.business_id
                WHERE c.id=:id AND b.slug=:slug
            """), {"id": call_id, "slug": slug})
            if existing.scalar_one_or_none() is None:
                raise HTTPException(404, "Call workspace was not found.")
            return
        if snapshot.messages:
            await conn.execute(text("""
                INSERT INTO conversation_messages (conversation_id, position, recorded_at, role, content, interrupted)
                VALUES (:id, :position, :recorded_at, :role, :content, :interrupted)
            """), [{"id": call_id, "position": position, **message.model_dump()}
                   for position, message in enumerate(snapshot.messages)])
        if snapshot.tools:
            await conn.execute(text("""
                INSERT INTO conversation_tools (conversation_id, position, recorded_at, name, status)
                VALUES (:id, :position, :recorded_at, :name, :status)
            """), [{"id": call_id, "position": position, **tool.model_dump()}
                   for position, tool in enumerate(snapshot.tools)])
        if snapshot.reply_latencies_ms:
            await conn.execute(text("""
                INSERT INTO conversation_reply_metrics (conversation_id, position, latency_ms)
                VALUES (:id, :position, :latency)
            """), [{"id": call_id, "position": position, "latency": latency}
                   for position, latency in enumerate(snapshot.reply_latencies_ms)])


@router.get("/conversations")
async def list_conversations(
    request: Request, response: Response, account: Account,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    limit: Annotated[int, Query(ge=1, le=PAGE_SIZE)] = PAGE_SIZE,
):
    response.headers["Cache-Control"] = "no-store"
    async with engine_for(request).connect() as conn:
        business = await business_for_account(conn, account.id)
        if business is None:
            raise HTTPException(403, "Set up your business first.")
        result = await conn.execute(text("""
            SELECT id, started_at, ended_at, status FROM conversations WHERE business_id=:business
            ORDER BY started_at DESC, id DESC LIMIT :limit OFFSET :offset
        """), {"business": business.id, "limit": limit + 1, "offset": (page - 1) * limit})
        rows = result.mappings().all()
    return {"conversations": [dict(row) for row in rows[:limit]], "has_more": len(rows) > limit}


@router.get("/conversations/{call_id}")
async def get_conversation(call_id: UUID, request: Request, response: Response, account: Account):
    response.headers["Cache-Control"] = "no-store"
    async with engine_for(request).connect() as conn:
        business = await business_for_account(conn, account.id)
        if business is None:
            raise HTTPException(403, "Set up your business first.")
        result = await conn.execute(text("""
            SELECT id, started_at, ended_at, status, transcript_truncated, tool_log_truncated, transcript_purged,
                (transcript_purged OR coalesce(ended_at <= now() - make_interval(days => CAST(:days AS integer)), false))
                    AS transcript_expired
            FROM conversations WHERE id=:id AND business_id=:business
        """), {"id": call_id, "business": business.id, "days": business.transcript_retention_days})
        call = result.mappings().one_or_none()
        if call is None:
            raise HTTPException(404, "Conversation was not found.")
        messages = []
        if not call.transcript_expired:
            rows = await conn.execute(text("""
                SELECT position, recorded_at, role, content, interrupted FROM conversation_messages
                WHERE conversation_id=:id ORDER BY position
            """), {"id": call_id})
            messages = [dict(row) for row in rows.mappings()]
        tools = await conn.execute(text("""
            SELECT position, recorded_at, name, status FROM conversation_tools
            WHERE conversation_id=:id ORDER BY position
        """), {"id": call_id})
        return {**call, "messages": messages, "tools": [dict(row) for row in tools.mappings()]}

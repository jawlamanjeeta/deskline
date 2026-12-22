"""Apply workspace transcript retention without dropping call metadata."""

import asyncio
import logging
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

logger = logging.getLogger(__name__)


async def purge_expired_transcripts(conn: AsyncConnection, business_id: UUID | None = None) -> None:
    await conn.execute(text("""
        WITH policies AS MATERIALIZED (
            SELECT id, transcript_retention_days FROM businesses
            WHERE transcript_retention_days IS NOT NULL AND (CAST(:business AS uuid) IS NULL OR id=:business)
            ORDER BY id FOR SHARE
        ), expired AS (
            UPDATE conversations c SET transcript_purged=true FROM policies b
            WHERE c.business_id=b.id AND NOT c.transcript_purged
            AND c.ended_at <= now() - make_interval(days => b.transcript_retention_days)
            RETURNING c.id
        )
        DELETE FROM conversation_messages m USING expired WHERE m.conversation_id=expired.id
    """), {"business": business_id})


async def run_transcript_retention(engine: AsyncEngine) -> None:
    while True:
        await asyncio.sleep(3600)
        try:
            async with engine.begin() as conn:
                await purge_expired_transcripts(conn)
        except SQLAlchemyError:
            logger.warning("Transcript retention sweep could not run", exc_info=True)

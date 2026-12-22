"""Project committed appointments into a dedicated Google Calendar."""

import argparse
import asyncio
import base64
import json
import logging
import os
from datetime import datetime
from functools import partial
from urllib.parse import quote
from uuid import UUID

from google.auth.transport.requests import Request
from google.auth.exceptions import GoogleAuthError
from google.oauth2.credentials import Credentials
from httpx2 import AsyncClient, HTTPError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from apps.backend.calendar_auth import CALENDAR_SCOPE, DEFAULT_TOKEN
from apps.backend.database import make_engine

logger = logging.getLogger("deskline.calendar")


class CalendarError(Exception):
    pass


class GoogleCalendar:
    def __init__(self, client: AsyncClient, calendar_id: str, credentials: Credentials):
        self.client = client
        self.credentials = credentials
        self.events_path = f"/calendars/{quote(calendar_id, safe='')}/events"
        self.refresh_request = partial(Request(), timeout=8)

    async def request(self, method: str, path: str, *, payload: dict | None = None):
        if not self.credentials.valid:
            await asyncio.to_thread(self.credentials.refresh, self.refresh_request)
        response = await self.client.request(
            method, self.events_path + path, json=payload,
            headers={"Authorization": f"Bearer {self.credentials.token}"},
        )
        if response.status_code == 401:
            self.credentials.token = None
        return response

    async def sync(self, appointment_id: UUID, service: str, start: datetime, end: datetime,
                   timezone: str, cancelled: bool) -> None:
        event_id = appointment_id.hex
        path = f"/{event_id}"
        if cancelled:
            response = await self.request("DELETE", path)
            if response.is_success or response.status_code in (404, 410):
                return
            raise CalendarError(f"Google Calendar HTTP {response.status_code}")

        payload = {
            "summary": service,
            "start": {"dateTime": start.isoformat(), "timeZone": timezone},
            "end": {"dateTime": end.isoformat(), "timeZone": timezone},
            "extendedProperties": {"private": {"desklineAppointmentId": event_id}},
        }
        response = await self.request("PUT", path, payload=payload)
        if response.status_code in (404, 410):
            response = await self.request("POST", "", payload={**payload, "id": event_id})
            if response.status_code == 409:
                response = await self.request("PUT", path, payload=payload)
        if not response.is_success:
            raise CalendarError(f"Google Calendar HTTP {response.status_code}")


async def sync_one(engine: AsyncEngine, calendar: GoogleCalendar, business_slug: str) -> bool:
    async with engine.begin() as conn:
        result = await conn.execute(text("""
            SELECT o.id, o.attempts, a.id AS appointment_id, a.starts_at, a.ends_at,
                   a.cancelled_at, s.name AS service, b.timezone
            FROM calendar_outbox o
            JOIN appointments a ON a.id=o.appointment_id
            JOIN businesses b ON b.id=a.business_id
            JOIN services s ON s.business_id=a.business_id AND s.slug=a.service_slug
            WHERE b.slug=:business AND o.completed_at IS NULL AND o.available_at <= now()
              AND NOT EXISTS (
                SELECT 1 FROM calendar_outbox earlier
                WHERE earlier.appointment_id=o.appointment_id AND earlier.id < o.id
                  AND earlier.completed_at IS NULL
              )
            ORDER BY o.id LIMIT 1 FOR UPDATE OF o SKIP LOCKED
        """), {"business": business_slug})
        event = result.one_or_none()
        if event is None:
            return False
        try:
            await calendar.sync(
                event.appointment_id, event.service, event.starts_at, event.ends_at,
                event.timezone, bool(event.cancelled_at),
            )
        except (CalendarError, GoogleAuthError, HTTPError) as exc:
            error = str(exc) if isinstance(exc, CalendarError) else type(exc).__name__
            delay = min(3600, 2 ** min(event.attempts + 1, 12))
            await conn.execute(text("""
                UPDATE calendar_outbox SET attempts=attempts+1, last_error=:error,
                    available_at=now() + make_interval(secs => :delay) WHERE id=:id
            """), {"id": event.id, "error": error, "delay": delay})
            logger.warning("Calendar sync will retry. Job %s. %s.", event.id, error)
        else:
            await conn.execute(text("""
                UPDATE calendar_outbox SET attempts=attempts+1, completed_at=now(), last_error=NULL
                WHERE id=:id
            """), {"id": event.id})
            logger.info("Calendar sync completed. Job %s.", event.id)
        return True


async def reconcile(engine: AsyncEngine, business_slug: str) -> int:
    async with engine.begin() as conn:
        result = await conn.execute(text("""
            INSERT INTO calendar_outbox(appointment_id)
            SELECT a.id FROM appointments a JOIN businesses b ON b.id=a.business_id
            WHERE b.slug=:business AND NOT EXISTS (
                SELECT 1 FROM calendar_outbox o WHERE o.appointment_id=a.id AND o.completed_at IS NULL
            )
        """), {"business": business_slug})
        return result.rowcount


async def run(once: bool, reconcile_all: bool) -> None:
    business = os.getenv("DESKLINE_BUSINESS_SLUG", "").strip()
    calendar_id = os.getenv("GOOGLE_CALENDAR_ID", "").strip()
    if not business or not calendar_id:
        raise SystemExit("Set DESKLINE_BUSINESS_SLUG and GOOGLE_CALENDAR_ID in the root .env file.")
    if calendar_id.lower() == "primary":
        raise SystemExit("Use the ID of a dedicated calendar for Deskline.")
    token_path = os.getenv("GOOGLE_CALENDAR_TOKEN_FILE", DEFAULT_TOKEN)
    try:
        encoded = os.getenv("GOOGLE_CALENDAR_TOKEN_B64", "").strip()
        if encoded:
            document = json.loads(base64.b64decode(encoded, validate=True))
            credentials = Credentials.from_authorized_user_info(document, [CALENDAR_SCOPE])
        else:
            credentials = Credentials.from_authorized_user_file(token_path, [CALENDAR_SCOPE])
    except (OSError, ValueError) as exc:
        raise SystemExit("Run the local calendar_auth command before starting Calendar sync.") from exc
    engine = make_engine()
    try:
        async with AsyncClient(base_url="https://www.googleapis.com/calendar/v3", timeout=8) as client:
            calendar = GoogleCalendar(client, calendar_id, credentials)
            try:
                probe = await calendar.request("GET", "?maxResults=1")
            except (GoogleAuthError, HTTPError) as exc:
                raise SystemExit(f"Could not authorize Calendar sync ({type(exc).__name__}).") from exc
            if not probe.is_success:
                raise SystemExit(f"Cannot read the dedicated Google Calendar (HTTP {probe.status_code}).")
            if reconcile_all:
                logger.info("Queued %s Calendar reconciliation jobs.", await reconcile(engine, business))
            while True:
                if not await sync_one(engine, calendar, business):
                    if once:
                        return
                    await asyncio.sleep(1)
    finally:
        await engine.dispose()


async def run_background() -> None:
    while True:
        try:
            await run(once=False, reconcile_all=False)
        except (Exception, SystemExit) as exc:
            logger.warning("Calendar sync stopped (%s). Retrying in 60 seconds.", type(exc).__name__)
        await asyncio.sleep(60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="Drain jobs currently ready and exit.")
    parser.add_argument("--reconcile", action="store_true", help="Requeue all appointments without a pending job.")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run(args.once, args.reconcile))

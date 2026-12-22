"""Business rules and transactional writes for Deskline appointments."""

import hashlib
import json
from datetime import UTC, date, datetime, timedelta
from secrets import token_hex
from typing import Literal
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection


class AppointmentError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def utc_now() -> datetime:
    return datetime.now(UTC)


async def business_for(conn: AsyncConnection, slug: str, *, lock: bool = False):
    statement = "SELECT * FROM businesses WHERE slug = :slug"
    if lock:
        statement += " FOR SHARE"
    result = await conn.execute(text(statement), {"slug": slug})
    business = result.mappings().one_or_none()
    if business is None:
        raise AppointmentError(503, "Configure a business before accepting appointments.")
    return business


async def business_for_account(conn: AsyncConnection, user_id, *, lock: Literal["share", "update"] | None = None):
    statement = """
        SELECT b.* FROM business_memberships m
        JOIN businesses b ON b.id=m.business_id
        WHERE m.user_id=:user ORDER BY b.slug LIMIT 1
    """
    if lock:
        statement += {"share": " FOR SHARE OF b", "update": " FOR UPDATE OF b"}[lock]
    result = await conn.execute(text(statement), {"user": user_id})
    return result.mappings().one_or_none()


async def business_details(conn: AsyncConnection, business) -> dict:
    services = await conn.execute(text("""
        SELECT slug, name, duration_minutes FROM services WHERE business_id = :id ORDER BY name
    """), {"id": business.id})
    hours = await conn.execute(text("""
        SELECT weekday, opens_at, closes_at FROM working_hours WHERE business_id = :id ORDER BY weekday
    """), {"id": business.id})
    return {
        "name": business.name,
        "timezone": business.timezone,
        "services": [dict(row) for row in services.mappings()],
        "hours": [dict(row) for row in hours.mappings()],
    }


async def slot_settings(conn: AsyncConnection, business, service: str, day: date):
    result = await conn.execute(text("""
        SELECT duration_minutes FROM services WHERE business_id = :id AND slug = :service
    """), {"id": business.id, "service": service})
    duration = result.scalar_one_or_none()
    if duration is None:
        raise AppointmentError(404, "Service was not found for this business.")
    result = await conn.execute(text("""
        SELECT opens_at, closes_at FROM working_hours WHERE business_id = :id AND weekday = :weekday
    """), {"id": business.id, "weekday": day.weekday()})
    return timedelta(minutes=duration), result.one_or_none()


def within_hours(start: datetime, end: datetime, zone: ZoneInfo, hours) -> bool:
    local_start, local_end = start.astimezone(zone), end.astimezone(zone)
    return (
        local_start.date() == local_end.date()
        and hours.opens_at <= local_start.time() < hours.closes_at
        and hours.opens_at < local_end.time() <= hours.closes_at
    )


async def availability(conn: AsyncConnection, business, service: str, day: date, *, moving=None) -> dict:
    zone = ZoneInfo(business.timezone)
    duration, hours = await slot_settings(conn, business, service, day)
    response = {"timezone": business.timezone, "slots": []}
    now = utc_now()
    if not hours or day < now.astimezone(zone).date():
        return response
    resources = await conn.execute(text("""
        SELECT slug, name FROM resources WHERE business_id = :id ORDER BY slug
    """), {"id": business.id})
    opening = datetime.combine(day, hours.opens_at)
    closing = datetime.combine(day, hours.closes_at)
    result = await conn.execute(text("""
        SELECT resource_slug, starts_at, ends_at FROM appointments
        WHERE business_id = :id AND cancelled_at IS NULL AND starts_at < :end AND ends_at > :start
          AND id IS DISTINCT FROM CAST(:moving AS uuid)
    """), {"id": business.id, "start": opening.replace(tzinfo=zone, fold=0),
           "end": closing.replace(tzinfo=zone, fold=1), "moving": moving})
    busy = result.all()
    resource_rows = resources.all()
    slots = []
    wall = opening
    while wall < closing:
        instants = {wall.replace(tzinfo=zone, fold=fold).astimezone(UTC) for fold in (0, 1)}
        for start in sorted(instants):
            end = start + duration
            if (
                start <= now or start.astimezone(zone).replace(tzinfo=None) != wall
                or not within_hours(start, end, zone, hours)
            ):
                continue
            for resource in resource_rows:
                if any(
                    item.resource_slug == resource.slug and item.starts_at < end and item.ends_at > start
                    for item in busy
                ):
                    continue
                slots.append({
                    "resource": resource.slug, "resource_name": resource.name,
                    "starts_at": start.astimezone(zone).isoformat(),
                    "ends_at": end.astimezone(zone).isoformat(),
                })
        wall += timedelta(minutes=business.slot_minutes)
    response["slots"] = sorted(slots, key=lambda slot: datetime.fromisoformat(slot["starts_at"]))
    return response


async def validate_slot(conn: AsyncConnection, business, service: str, resource: str, start: datetime):
    start = start.astimezone(UTC)
    zone = ZoneInfo(business.timezone)
    local = start.astimezone(zone)
    if start <= utc_now():
        raise AppointmentError(422, "Choose a time in the future.")
    duration, hours = await slot_settings(conn, business, service, local.date())
    end = start + duration
    if not hours or not within_hours(start, end, zone, hours):
        raise AppointmentError(422, "The appointment falls outside working hours.")
    opens = datetime.combine(local.date(), hours.opens_at)
    if (local.replace(tzinfo=None) - opens) % timedelta(minutes=business.slot_minutes):
        raise AppointmentError(422, "Choose a listed slot start time.")
    result = await conn.execute(text("""
        SELECT 1 FROM resources WHERE business_id = :id AND slug = :resource
    """), {"id": business.id, "resource": resource})
    if not result.scalar_one_or_none():
        raise AppointmentError(404, "Resource was not found for this business.")
    return start, end


def appointment_view(row, zone: ZoneInfo) -> dict:
    return {
        "reference": row.reference,
        "status": "cancelled" if row.cancelled_at else "booked",
        "service": row.service_slug,
        "resource": row.resource_slug,
        "starts_at": row.starts_at.astimezone(zone).isoformat(),
        "ends_at": row.ends_at.astimezone(zone).isoformat(),
    }


def sync_status(row) -> str:
    if row and row.completed_at:
        return "synced"
    if row and row.last_error:
        return "retrying"
    return "pending"


async def list_appointments(conn: AsyncConnection, business, start: date, end: date) -> list[dict]:
    if not 1 <= (end - start).days <= 62:
        raise AppointmentError(422, "Choose an appointment window of one to 62 days.")
    zone = ZoneInfo(business.timezone)
    result = await conn.execute(text("""
        SELECT a.reference, a.customer_name, a.service_slug, a.resource_slug,
               a.starts_at, a.ends_at, a.cancelled_at, s.name AS service_name,
               r.name AS resource_name, latest.completed_at, latest.last_error
        FROM appointments a
        JOIN services s ON s.business_id=a.business_id AND s.slug=a.service_slug
        JOIN resources r ON r.business_id=a.business_id AND r.slug=a.resource_slug
        LEFT JOIN LATERAL (
            SELECT completed_at, last_error FROM calendar_outbox
            WHERE appointment_id=a.id ORDER BY id DESC LIMIT 1
        ) latest ON true
        WHERE a.business_id=:id AND a.starts_at >= :start AND a.starts_at < :end
        ORDER BY a.starts_at, a.reference
    """), {"id": business.id, "start": datetime.combine(start, datetime.min.time(), zone),
           "end": datetime.combine(end, datetime.min.time(), zone)})
    return [{
        **appointment_view(row, zone), "customer_name": row.customer_name,
        "service_name": row.service_name, "resource_name": row.resource_name,
        "calendar_status": sync_status(row),
    } for row in result]


async def find_appointment(conn: AsyncConnection, business_id, reference: str, *, lock=False):
    statement = "SELECT * FROM appointments WHERE business_id = :business AND reference = :ref"
    if lock:
        statement += " FOR UPDATE"
    result = await conn.execute(text(statement), {"business": business_id, "ref": reference.lower()})
    appointment = result.mappings().one_or_none()
    if appointment is None:
        raise AppointmentError(404, "Appointment reference was not found.")
    return appointment


async def mutate(conn: AsyncConnection, business, operation: str, reference: str | None,
                 body: dict, request_key: str) -> dict:
    fingerprint = hashlib.sha256(
        json.dumps([operation, reference, body], sort_keys=True, default=str).encode()
    ).hexdigest()
    params = {"business": business.id, "key": request_key, "fingerprint": fingerprint}
    claimed = await conn.execute(text("""
        INSERT INTO appointment_requests(business_id, request_key, fingerprint)
        VALUES (:business, :key, :fingerprint)
        ON CONFLICT DO NOTHING RETURNING request_key
    """), params)
    if claimed.scalar_one_or_none() is None:
        existing = await conn.execute(text("""
            SELECT fingerprint, response FROM appointment_requests
            WHERE business_id = :business AND request_key = :key
        """), params)
        previous = existing.one()
        if previous.fingerprint != fingerprint:
            raise AppointmentError(409, "The idempotency key was used for a different request.")
        return previous.response

    try:
        row, changed = await write_appointment(conn, business, operation, reference, body)
    except IntegrityError as exc:
        if getattr(exc.orig, "sqlstate", None) == "23P01":
            raise AppointmentError(409, "That time was just taken. Choose another slot.") from exc
        raise
    if changed:
        await conn.execute(text("""
            INSERT INTO calendar_outbox(appointment_id) VALUES (:id)
        """), {"id": row.id})
    response = appointment_view(row, ZoneInfo(business.timezone))
    await conn.execute(text("""
        UPDATE appointment_requests SET response = CAST(:response AS jsonb)
        WHERE business_id = :business AND request_key = :key
    """), {**params, "response": json.dumps(response)})
    return response


async def write_appointment(conn: AsyncConnection, business, operation: str,
                            reference: str | None, body: dict):
    if operation == "book":
        start, end = await validate_slot(conn, business, body["service"], body["resource"], body["starts_at"])
        result = await conn.execute(text("""
            INSERT INTO appointments(
                id, business_id, reference, service_slug, resource_slug, customer_name, starts_at, ends_at
            ) VALUES (:id, :business, :ref, :service, :resource, :name, :start, :end)
            RETURNING *
        """), {"id": uuid4(), "business": business.id, "ref": token_hex(8),
               "service": body["service"], "resource": body["resource"],
               "name": body["customer_name"], "start": start, "end": end})
        return result.mappings().one(), True

    existing = await find_appointment(conn, business.id, reference, lock=True)
    if operation == "cancel":
        if existing.cancelled_at:
            return existing, False
        if existing.starts_at <= utc_now():
            raise AppointmentError(422, "Past appointments cannot be changed.")
        result = await conn.execute(text("""
            UPDATE appointments SET cancelled_at = now(), updated_at = now() WHERE id = :id RETURNING *
        """), {"id": existing.id})
        return result.mappings().one(), True

    if existing.cancelled_at:
        raise AppointmentError(409, "This appointment has already been cancelled.")
    if existing.starts_at <= utc_now():
        raise AppointmentError(422, "Past appointments cannot be changed.")
    start, end = await validate_slot(conn, business, existing.service_slug, body["resource"], body["starts_at"])
    result = await conn.execute(text("""
        UPDATE appointments SET resource_slug = :resource, starts_at = :start, ends_at = :end,
        updated_at = now() WHERE id = :id RETURNING *
    """), {"id": existing.id, "resource": body["resource"], "start": start, "end": end})
    return result.mappings().one(), True

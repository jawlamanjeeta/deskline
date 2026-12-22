import os
import secrets
from datetime import date
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

import jwt
from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AwareDatetime, BaseModel, ConfigDict, StringConstraints
from sqlalchemy import text

from apps.backend.accounts import Account, current_account, engine_for
from apps.backend.integration_status import calendar_configured
from apps.backend.voice_scope import HEADER, verify_voice_scope
from apps.backend.appointments import (
    AppointmentError, appointment_view, availability, business_details, business_for, business_for_account,
    find_appointment, list_appointments, mutate, sync_status,
)

router = APIRouter(prefix="/api", tags=["appointments"])
bearer = HTTPBearer(auto_error=False)
Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{0,62}$")]
Reference = Annotated[str, Path(pattern=r"^[0-9a-fA-F]{16}$")]
RequestKey = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)]


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmed: Literal[True]


class MoveAppointment(Confirmation):
    resource: Slug
    starts_at: AwareDatetime


class BookAppointment(MoveAppointment):
    service: Slug
    customer_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


async def tenant_connection(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
):
    key = os.getenv("DESKLINE_APPOINTMENT_API_KEY", "").strip()
    slug = os.getenv("DESKLINE_BUSINESS_SLUG", "").strip()
    if not request.app.state.appointment_engine:
        raise HTTPException(503, "Appointment management is unavailable in this session.")
    use_worker = bool(key and credentials and secrets.compare_digest(key.encode(), credentials.credentials.encode()))
    scope = request.headers.get(HEADER)
    if scope is not None:
        if not use_worker:
            raise HTTPException(401, "Workspace voice credentials are invalid.")
        try:
            slug = verify_voice_scope(scope, key)
        except jwt.InvalidTokenError as exc:
            raise HTTPException(401, "Workspace voice scope has expired or is invalid.") from exc
    account = None if use_worker else await current_account(request, credentials)
    try:
        async with request.app.state.appointment_engine.begin() as conn:
            # Read one consistent set of booking rules while settings edits wait for this transaction.
            business = (await business_for(conn, slug, lock=True) if use_worker
                        else await business_for_account(conn, account.id, lock="share"))
            if business is None:
                raise HTTPException(403, "Set up your business first.")
            yield conn, business
    except AppointmentError as exc:
        raise HTTPException(exc.status, str(exc)) from exc


# Function-scoped dependencies finish the transaction before FastAPI sends a success response.
Tenant = Annotated[tuple, Depends(tenant_connection, scope="function")]


@router.get("/business")
async def get_business(tenant: Tenant):
    return await business_details(*tenant)


@router.get("/availability")
async def get_availability(
    tenant: Tenant, service: Slug, day: date,
    moving: Annotated[str | None, Query(pattern=r"^[0-9a-fA-F]{16}$")] = None,
):
    conn, business = tenant
    appointment = await find_appointment(conn, business.id, moving) if moving else None
    if appointment is not None and (appointment.cancelled_at or appointment.service_slug != service):
        raise AppointmentError(422, "Choose the service on the active appointment.")
    return await availability(conn, business, service, day, moving=appointment.id if appointment else None)


@router.get("/appointments")
async def get_appointments(start: date, end: date, request: Request, response: Response, account: Account):
    response.headers["Cache-Control"] = "no-store"
    async with engine_for(request).connect() as conn:
        business = await business_for_account(conn, account.id)
        if business is None:
            raise HTTPException(403, "Set up your business first.")
        try:
            items = await list_appointments(conn, business, start, end)
        except AppointmentError as exc:
            raise HTTPException(exc.status, str(exc)) from exc
    return {"appointments": items, "calendar_configured": calendar_configured(business.slug)}


@router.post("/appointments", status_code=201)
async def book_appointment(body: BookAppointment, key: RequestKey, tenant: Tenant):
    return await mutate(*tenant, "book", None, body.model_dump(), key)


@router.get("/appointments/upcoming")
async def upcoming_appointments(request: Request, response: Response, account: Account):
    response.headers["Cache-Control"] = "no-store"
    async with engine_for(request).connect() as conn:
        business = await business_for_account(conn, account.id)
        if business is None:
            raise HTTPException(403, "Set up your business first.")
        rows = await conn.execute(text("""
            SELECT a.reference, a.customer_name, a.starts_at, s.name AS service_name
            FROM appointments a JOIN services s ON s.business_id=a.business_id AND s.slug=a.service_slug
            WHERE a.business_id=:business AND a.cancelled_at IS NULL AND a.starts_at >= now()
            ORDER BY a.starts_at, a.reference LIMIT 5
        """), {"business": business.id})
        zone = ZoneInfo(business.timezone)
        return {"appointments": [{**row, "starts_at": row.starts_at.astimezone(zone)} for row in rows.mappings()]}


@router.get("/appointments/{reference}")
async def get_appointment(reference: Reference, tenant: Tenant):
    conn, business = tenant
    appointment = await find_appointment(conn, business.id, reference)
    outbox = (await conn.execute(text("""
        SELECT completed_at, last_error FROM calendar_outbox
        WHERE appointment_id = :id ORDER BY id DESC LIMIT 1
    """), {"id": appointment.id})).one_or_none()
    return {**appointment_view(appointment, ZoneInfo(business.timezone)), "calendar_status": sync_status(outbox)}


@router.patch("/appointments/{reference}")
async def reschedule_appointment(reference: Reference, body: MoveAppointment, key: RequestKey, tenant: Tenant):
    return await mutate(*tenant, "move", reference.lower(), body.model_dump(), key)


@router.delete("/appointments/{reference}")
async def cancel_appointment(reference: Reference, body: Confirmation, key: RequestKey, tenant: Tenant):
    return await mutate(*tenant, "cancel", reference.lower(), body.model_dump(), key)

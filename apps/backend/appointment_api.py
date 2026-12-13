import os
import secrets
from datetime import date
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AwareDatetime, BaseModel, ConfigDict, StringConstraints
from sqlalchemy import text

from apps.backend.appointments import (
    AppointmentError, appointment_view, availability, business_details, business_for,
    find_appointment, mutate,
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
    if not key or not slug or not request.app.state.appointment_engine:
        raise HTTPException(503, "Appointment management is unavailable in this session.")
    if credentials is None or not secrets.compare_digest(
        key.encode(), credentials.credentials.encode()
    ):
        raise HTTPException(401, "Appointment API credentials are invalid.")
    try:
        async with request.app.state.appointment_engine.begin() as conn:
            yield conn, await business_for(conn, slug)
    except AppointmentError as exc:
        raise HTTPException(exc.status, str(exc)) from exc


# Function-scoped dependencies finish the transaction before FastAPI sends a success response.
Tenant = Annotated[tuple, Depends(tenant_connection, scope="function")]


@router.get("/business")
async def get_business(tenant: Tenant):
    return await business_details(*tenant)


@router.get("/availability")
async def get_availability(tenant: Tenant, service: Slug, day: date):
    return await availability(*tenant, service, day)


@router.post("/appointments", status_code=201)
async def book_appointment(body: BookAppointment, key: RequestKey, tenant: Tenant):
    return await mutate(*tenant, "book", None, body.model_dump(), key)


@router.get("/appointments/{reference}")
async def get_appointment(reference: Reference, tenant: Tenant):
    conn, business = tenant
    appointment = await find_appointment(conn, business.id, reference)
    outbox = (await conn.execute(text("""
        SELECT completed_at, last_error FROM calendar_outbox
        WHERE appointment_id = :id ORDER BY id DESC LIMIT 1
    """), {"id": appointment.id})).one()
    status = "pending"
    if outbox.completed_at:
        status = "synced"
    elif outbox.last_error:
        status = "retrying"
    return {**appointment_view(appointment, ZoneInfo(business.timezone)), "calendar_status": status}


@router.patch("/appointments/{reference}")
async def reschedule_appointment(reference: Reference, body: MoveAppointment, key: RequestKey, tenant: Tenant):
    return await mutate(*tenant, "move", reference.lower(), body.model_dump(), key)


@router.delete("/appointments/{reference}")
async def cancel_appointment(reference: Reference, body: Confirmation, key: RequestKey, tenant: Tenant):
    return await mutate(*tenant, "cancel", reference.lower(), body.model_dump(), key)

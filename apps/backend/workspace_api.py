"""Read and provision the workspace belonging to the signed-in account."""

from datetime import time
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError, field_validator, model_validator
from sqlalchemy import text

from apps.backend.accounts import Account, engine_for
from apps.backend.appointments import business_details, business_for_account
from apps.backend.seed_business import Business, Hours, Service, save_business, save_schedule

router = APIRouter(prefix="/api/workspace", tags=["workspace"])
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Day = Annotated[int, Field(ge=0, le=6)]
TimeZone = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class SetupBusiness(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name
    timezone: TimeZone
    service: Name
    duration_minutes: int = Field(ge=5, le=480)
    slot_minutes: int = Field(ge=5, le=120)
    resource: Name
    days: set[Day] = Field(min_length=1, max_length=7)
    opens_at: time
    closes_at: time


class EditableService(Service):
    model_config = ConfigDict(extra="forbid")
    name: Name


class AgentSchedule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    slot_minutes: int = Field(ge=5, le=120)
    services: list[EditableService] = Field(min_length=1, max_length=50)
    hours: list[Hours] = Field(max_length=7)

    @model_validator(mode="after")
    def unique_rows(self):
        if len({service.slug for service in self.services}) != len(self.services):
            raise ValueError("Service IDs must be unique.")
        if len({day.weekday for day in self.hours}) != len(self.hours):
            raise ValueError("Use one opening and closing time per day.")
        return self


class AgentSettings(AgentSchedule):
    name: Name
    timezone: TimeZone

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str) -> str:
        return Business.valid_timezone(value)


@router.get("")
async def get_workspace(request: Request, response: Response, account: Account):
    response.headers["Cache-Control"] = "no-store"
    async with engine_for(request).connect() as conn:
        business = await business_for_account(conn, account.id, lock="share")
        details = await business_details(conn, business) if business else None
        if business:
            resources = await conn.execute(text("""
                SELECT name FROM resources WHERE business_id=:id ORDER BY name
            """), {"id": business.id})
            details["resources"] = list(resources.scalars())
            details["slot_minutes"] = business.slot_minutes
    return {"account": {"name": account.display_name, "email": account.email}, "business": details}


@router.put("/agent-settings", status_code=204)
async def update_agent_settings(body: AgentSettings | AgentSchedule, request: Request, account: Account):
    async with engine_for(request).begin() as conn:
        business = await business_for_account(conn, account.id, lock="update")
        if business is None:
            raise HTTPException(403, "Set up your business first.")
        current = await conn.execute(text("SELECT slug FROM services WHERE business_id=:id"), {"id": business.id})
        submitted = {service.slug for service in body.services}
        if not set(current.scalars()).issubset(submitted):
            raise HTTPException(409, "This form is missing existing services. Reload settings and try again.")
        changes = body.model_dump(exclude={"services", "hours"})
        await conn.execute(text("""
            UPDATE businesses
            SET name=COALESCE(:name, name), timezone=COALESCE(:timezone, timezone), slot_minutes=:slot_minutes
            WHERE id=:id
        """), {"id": business.id, "name": None, "timezone": None, **changes})
        await save_schedule(conn, business.id, body.services, body.hours)


@router.post("/onboarding", status_code=201)
async def onboard(body: SetupBusiness, request: Request, account: Account):
    try:
        spec = Business.model_validate({
            "slug": f"business-{uuid4().hex}", "name": body.name,
            "timezone": body.timezone, "slot_minutes": body.slot_minutes,
            "services": [{"slug": "service", "name": body.service, "duration_minutes": body.duration_minutes}],
            "resources": [{"slug": "resource", "name": body.resource}],
            "hours": [
                {"weekday": day, "opens_at": body.opens_at, "closes_at": body.closes_at}
                for day in sorted(body.days)
            ],
        })
    except ValidationError as exc:
        raise HTTPException(422, "Enter a valid time zone and opening hours.") from exc
    async with engine_for(request).begin() as conn:
        await conn.execute(text("SELECT id FROM account_users WHERE id=:user FOR UPDATE"), {"user": account.id})
        if await business_for_account(conn, account.id) is not None:
            raise HTTPException(409, "Your business is already set up.")
        business_id = await save_business(conn, spec)
        await conn.execute(text("""
            INSERT INTO business_memberships(user_id, business_id) VALUES (:user, :business)
        """), {"user": account.id, "business": business_id})
    return {"name": spec.name}

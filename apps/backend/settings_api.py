"""Read and update settings for the signed-in operator and their business."""

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator
from sqlalchemy import text

from apps.backend.accounts import Account, engine_for
from apps.backend.appointments import business_for_account
from apps.backend.integration_status import calendar_configured, password_email_mode
from apps.backend.seed_business import Business
from apps.backend.transcript_retention import purge_expired_transcripts
from apps.backend.workspace_api import Name, TimeZone

router = APIRouter(prefix="/api/settings", tags=["settings"])


class SettingsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Profile(SettingsInput):
    display_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class BusinessSettings(SettingsInput):
    name: Name
    timezone: TimeZone

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str) -> str:
        return Business.valid_timezone(value)


class Notifications(SettingsInput):
    notify_appointments: bool
    notify_call_failures: bool


class TranscriptPrivacy(SettingsInput):
    retention_days: Literal[7, 30, 90] | None
    confirm_expiry: bool = False


@router.get("")
async def get_settings(request: Request, response: Response, account: Account):
    response.headers["Cache-Control"] = "no-store"
    async with engine_for(request).connect() as conn:
        business = await business_for_account(conn, account.id)
        if business is None:
            raise HTTPException(403, "Set up your business first.")
        preferences = (await conn.execute(text("""
            SELECT notify_appointments, notify_call_failures FROM account_users WHERE id=:id
        """), {"id": account.id})).mappings().one()
        events = await conn.execute(text("""
            SELECT * FROM (
                SELECT 'appointment' AS kind, updated_at AS occurred_at,
                    CASE WHEN cancelled_at IS NOT NULL THEN 'Appointment cancelled'
                         WHEN updated_at > created_at THEN 'Appointment rescheduled'
                         ELSE 'Appointment booked' END AS title,
                    CAST(NULL AS uuid) AS conversation_id
                FROM appointments WHERE business_id=:business AND :notify_appointments AND updated_at >= now() - interval '7 days'
                UNION ALL
                SELECT 'call', ended_at, CASE WHEN status='failed' THEN 'Call failed' ELSE 'Call interrupted' END, id
                FROM conversations WHERE business_id=:business AND :notify_call_failures
                  AND status IN ('failed', 'interrupted') AND ended_at >= now() - interval '7 days'
            ) activity ORDER BY occurred_at DESC LIMIT 10
        """), {"business": business.id, **preferences})
        return {
            "business": {"name": business.name, "timezone": business.timezone,
                         "transcript_retention_days": business.transcript_retention_days},
            "integrations": {"calendar_configured": calendar_configured(business.slug), "password_email": password_email_mode()},
            "notifications": {**preferences, "recent": [dict(row) for row in events.mappings()]},
        }


@router.put("/profile", status_code=204)
async def update_profile(body: Profile, request: Request, account: Account):
    async with engine_for(request).begin() as conn:
        await conn.execute(text("UPDATE account_users SET display_name=:display_name WHERE id=:id"),
                           {"id": account.id, **body.model_dump()})


@router.put("/business", status_code=204)
async def update_business(body: BusinessSettings, request: Request, account: Account):
    async with engine_for(request).begin() as conn:
        business = await business_for_account(conn, account.id, lock="update")
        if business is None:
            raise HTTPException(403, "Set up your business first.")
        await conn.execute(text("UPDATE businesses SET name=:name, timezone=:timezone WHERE id=:id"),
                           {"id": business.id, **body.model_dump()})


@router.put("/notifications", status_code=204)
async def update_notifications(body: Notifications, request: Request, account: Account):
    async with engine_for(request).begin() as conn:
        await conn.execute(text("""
            UPDATE account_users SET notify_appointments=:notify_appointments,
                notify_call_failures=:notify_call_failures WHERE id=:id
        """), {"id": account.id, **body.model_dump()})


@router.put("/transcript-retention", status_code=204)
async def update_retention(body: TranscriptPrivacy, request: Request, account: Account):
    if body.retention_days is not None and not body.confirm_expiry:
        raise HTTPException(422, "Confirm that transcripts older than the selected limit will be deleted.")
    async with engine_for(request).begin() as conn:
        business = await business_for_account(conn, account.id, lock="update")
        if business is None:
            raise HTTPException(403, "Set up your business first.")
        await conn.execute(text("UPDATE businesses SET transcript_retention_days=:days WHERE id=:id"),
                           {"days": body.retention_days, "id": business.id})
        if body.retention_days is not None:
            await purge_expired_transcripts(conn, business.id)

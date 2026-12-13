"""Load business details from a JSON file without touching existing appointments."""

import argparse
import asyncio
from datetime import time
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import text

from apps.backend.appointment_api import Slug
from apps.backend.database import make_engine


class Resource(BaseModel):
    slug: Slug
    name: str = Field(min_length=1, max_length=100)


class Service(Resource):
    duration_minutes: int = Field(ge=5, le=480)


class Hours(BaseModel):
    weekday: int = Field(ge=0, le=6)
    opens_at: time
    closes_at: time

    @model_validator(mode="after")
    def valid_hours(self):
        if self.opens_at.tzinfo or self.closes_at.tzinfo or self.opens_at >= self.closes_at:
            raise ValueError("Use local opening and closing times on the same day.")
        return self


class Business(Resource):
    timezone: str
    slot_minutes: int = Field(ge=5, le=120)
    services: list[Service] = Field(min_length=1)
    resources: list[Resource] = Field(min_length=1)
    hours: list[Hours] = Field(min_length=1)

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (KeyError, ValueError) as exc:
            raise ValueError("Use an IANA timezone, such as Asia/Kolkata.") from exc
        return value


async def seed(spec: Business) -> None:
    engine = make_engine()
    try:
        async with engine.begin() as conn:
            result = await conn.execute(text("""
                INSERT INTO businesses(id, slug, name, timezone, slot_minutes)
                VALUES (:id, :slug, :name, :timezone, :slot_minutes)
                ON CONFLICT (slug) DO UPDATE SET name = excluded.name,
                    timezone = excluded.timezone, slot_minutes = excluded.slot_minutes
                RETURNING id
            """), {**spec.model_dump(exclude={"services", "resources", "hours"}), "id": uuid4()})
            business_id = result.scalar_one()
            await conn.execute(text("""
                INSERT INTO services(business_id, slug, name, duration_minutes)
                VALUES (:business_id, :slug, :name, :duration_minutes)
                ON CONFLICT (business_id, slug) DO UPDATE SET name = excluded.name,
                    duration_minutes = excluded.duration_minutes
            """), [dict(service.model_dump(), business_id=business_id) for service in spec.services])
            await conn.execute(text("""
                INSERT INTO resources(business_id, slug, name)
                VALUES (:business_id, :slug, :name)
                ON CONFLICT (business_id, slug) DO UPDATE SET name = excluded.name
            """), [dict(resource.model_dump(), business_id=business_id) for resource in spec.resources])
            await conn.execute(
                text("DELETE FROM working_hours WHERE business_id = :id"), {"id": business_id}
            )
            await conn.execute(text("""
                INSERT INTO working_hours(business_id, weekday, opens_at, closes_at)
                VALUES (:business_id, :weekday, :opens_at, :closes_at)
            """), [dict(hours.model_dump(), business_id=business_id) for hours in spec.hours])
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    business = Business.model_validate_json(args.file.read_text(encoding="utf-8"))
    asyncio.run(seed(business))
    print(f"Business ready: {business.slug}")


if __name__ == "__main__":
    main()

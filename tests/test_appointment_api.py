import asyncio
import os
import unittest
from datetime import timedelta
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import text

from apps.backend.appointments import utc_now
from apps.backend.calendar_sync import CalendarError, reconcile, sync_one
from apps.backend.database import make_engine
from apps.backend.main import app
from apps.backend.seed_business import Business, seed


@unittest.skipUnless(
    os.getenv("DESKLINE_TEST_DATABASE_URL"), "Requires a migrated test PostgreSQL database",
)
class AppointmentApiTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.slug = f"test-{uuid4().hex}"
        env = patch.dict(os.environ, {
            "DATABASE_URL": os.environ["DESKLINE_TEST_DATABASE_URL"],
            "DESKLINE_APPOINTMENT_API_KEY": "test-secret",
            "DESKLINE_BUSINESS_SLUG": self.slug,
        })
        env.start()
        self.addCleanup(env.stop)
        self.day = (utc_now() + timedelta(days=7)).date()
        await self.seed_business(self.slug)
        lifespan = app.router.lifespan_context(app)
        await lifespan.__aenter__()
        self.addAsyncCleanup(lifespan.__aexit__, None, None, None)
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)
        self.headers = {"Authorization": "Bearer test-secret"}

    async def seed_business(self, slug):
        await seed(Business.model_validate({
            "slug": slug, "name": "Test Services", "timezone": "Asia/Kolkata", "slot_minutes": 30,
            "services": [{"slug": "visit", "name": "Visit", "duration_minutes": 45}],
            "resources": [{"slug": "room", "name": "Room"}],
            "hours": [
                {"weekday": weekday, "opens_at": "09:00", "closes_at": "12:00"} for weekday in range(7)
            ],
        }))
        self.addAsyncCleanup(self.delete_business, slug)

    async def delete_business(self, slug):
        engine = make_engine()
        try:
            async with engine.begin() as conn:
                await conn.execute(text("""
                    DELETE FROM calendar_outbox WHERE appointment_id IN (
                        SELECT a.id FROM appointments a JOIN businesses b ON b.id=a.business_id
                        WHERE b.slug=:slug
                    )
                """), {"slug": slug})
                for table in ("appointment_requests", "appointments", "working_hours", "services", "resources"):
                    await conn.execute(text(f"""
                        DELETE FROM {table} WHERE business_id = (SELECT id FROM businesses WHERE slug=:slug)
                    """), {"slug": slug})
                await conn.execute(text("DELETE FROM businesses WHERE slug=:slug"), {"slug": slug})
        finally:
            await engine.dispose()

    def appointment(self, time="09:00", **changes):
        return {
            "customer_name": "Example Caller", "service": "visit", "resource": "room",
            "starts_at": f"{self.day}T{time}:00+05:30", "confirmed": True, **changes,
        }

    async def book(self, key, **body):
        return await self.client.post(
            "/api/appointments", json=self.appointment(**body),
            headers={**self.headers, "Idempotency-Key": key},
        )

    async def test_availability_booking_and_retry(self):
        self.assertEqual((await self.client.get("/api/business")).status_code, 401)
        params = {"day": str(self.day), "service": "visit"}
        opening = await self.client.get("/api/availability", headers=self.headers, params=params)
        self.assertEqual(opening.json()["slots"][0]["starts_at"], self.appointment()["starts_at"])
        self.assertEqual((await self.book("missing-confirmation", confirmed=False)).status_code, 422)
        self.assertEqual((await self.book("after-hours", time="11:30")).status_code, 422)
        created = await self.book("same")
        self.assertEqual(created.status_code, 201, created.text)
        self.assertEqual((await self.book("same")).json(), created.json())
        self.assertEqual((await self.book("same", customer_name="Different")).status_code, 409)
        slots = (await self.client.get("/api/availability", headers=self.headers, params=params)).json()["slots"]
        self.assertTrue(slots[0]["starts_at"].endswith("T10:00:00+05:30"))

    async def test_concurrent_overlap_and_lifecycle(self):
        first, second = await asyncio.gather(self.book("one"), self.book("two", time="09:30"))
        self.assertEqual(sorted((first.status_code, second.status_code)), [201, 409])
        booked = first if first.status_code == 201 else second
        ref = booked.json()["reference"]
        endpoint = f"/api/appointments/{ref}"
        moved = await self.client.patch(
            endpoint, headers={**self.headers, "Idempotency-Key": "move"},
            json={"resource": "room", "starts_at": self.appointment(time="10:00")["starts_at"], "confirmed": True},
        )
        self.assertEqual(moved.status_code, 200, moved.text)
        self.assertEqual(moved.json()["reference"], ref)
        cancelled = await self.client.request(
            "DELETE", endpoint, headers={**self.headers, "Idempotency-Key": "cancel"},
            json={"confirmed": True},
        )
        self.assertEqual(cancelled.json()["status"], "cancelled")
        async with app.state.appointment_engine.connect() as conn:
            result = await conn.execute(text("""
                SELECT count(*) FROM calendar_outbox o JOIN appointments a ON a.id=o.appointment_id
                WHERE a.reference = :ref
            """), {"ref": ref})
            self.assertEqual(result.scalar_one(), 3)

    async def test_reference_is_scoped_to_the_configured_business(self):
        created = await self.book("scope")
        self.assertEqual(created.status_code, 201, created.text)
        other = f"test-{uuid4().hex}"
        await self.seed_business(other)
        with patch.dict(os.environ, {"DESKLINE_BUSINESS_SLUG": other}):
            lookup = await self.client.get(
                f"/api/appointments/{created.json()['reference']}", headers=self.headers,
            )
            self.assertEqual(lookup.status_code, 404)
            self.assertEqual((await self.book("scope")).status_code, 201)

    async def test_calendar_retry_keeps_booking_and_reuses_event_identity(self):
        created = await self.book("calendar")
        self.assertEqual(created.status_code, 201, created.text)
        endpoint = f"/api/appointments/{created.json()['reference']}"
        sync = AsyncMock(side_effect=[CalendarError("Google Calendar HTTP 503"), None])
        calendar = unittest.mock.Mock(sync=sync)
        engine = app.state.appointment_engine
        self.assertTrue(await sync_one(engine, calendar, self.slug))
        status = (await self.client.get(endpoint, headers=self.headers)).json()
        self.assertEqual((status["status"], status["calendar_status"]), ("booked", "retrying"))
        self.assertFalse(await sync_one(engine, calendar, self.slug))
        async with engine.begin() as conn:
            await conn.execute(text("""
                UPDATE calendar_outbox SET available_at=now() WHERE appointment_id IN (
                    SELECT a.id FROM appointments a JOIN businesses b ON b.id=a.business_id
                    WHERE b.slug=:slug
                )
            """), {"slug": self.slug})
        self.assertTrue(await sync_one(engine, calendar, self.slug))
        self.assertEqual(sync.await_args_list[0], sync.await_args_list[1])
        status = (await self.client.get(endpoint, headers=self.headers)).json()
        self.assertEqual(status["calendar_status"], "synced")
        self.assertEqual(await reconcile(engine, self.slug), 1)
        self.assertEqual(await reconcile(engine, self.slug), 0)

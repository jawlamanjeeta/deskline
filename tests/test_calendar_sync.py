import json
import unittest
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from google.oauth2.credentials import Credentials
from httpx2 import AsyncClient, MockTransport, Response

from apps.backend.calendar_sync import CalendarError, GoogleCalendar


class CalendarSyncTest(unittest.IsolatedAsyncioTestCase):
    async def test_stable_event_id_for_create_update_and_delete(self):
        calls = []
        statuses = iter((404, 409, 200, 200, 204, 410))

        def google(request):
            calls.append((request.method, request.url.path, json.loads(request.content or b"null")))
            self.assertEqual(request.headers["authorization"], "Bearer test-token")
            return Response(next(statuses))

        async with AsyncClient(base_url="https://example.test/calendar/v3", transport=MockTransport(google)) as client:
            calendar = GoogleCalendar(client, "test@example.test", Credentials(token="test-token"))
            appointment_id = uuid4()
            start = datetime(2027, 1, 5, 9, tzinfo=UTC)
            end = start + timedelta(minutes=30)
            await calendar.sync(appointment_id, "Consultation", start, end, "Asia/Kolkata", False)
            await calendar.sync(appointment_id, "Consultation", end, end + timedelta(minutes=30), "Asia/Kolkata", False)
            await calendar.sync(appointment_id, "Consultation", end, end, "Asia/Kolkata", True)
            await calendar.sync(appointment_id, "Consultation", end, end, "Asia/Kolkata", True)

        self.assertEqual([call[0] for call in calls], ["PUT", "POST", "PUT", "PUT", "DELETE", "DELETE"])
        self.assertEqual(calls[1][2]["id"], appointment_id.hex)
        self.assertTrue(all(call[1].endswith(appointment_id.hex) for call in calls if call[0] != "POST"))
        self.assertEqual(calls[3][2]["start"]["dateTime"], end.isoformat())

    async def test_quota_failure_is_reported_to_outbox(self):
        async with AsyncClient(
            base_url="https://example.test",
            transport=MockTransport(lambda request: Response(429)),
        ) as client:
            calendar = GoogleCalendar(client, "test", Credentials(token="test-token"))
            start = datetime(2027, 1, 5, 9, tzinfo=UTC)
            with self.assertRaisesRegex(CalendarError, "HTTP 429"):
                await calendar.sync(uuid4(), "Visit", start, start, "Asia/Kolkata", False)

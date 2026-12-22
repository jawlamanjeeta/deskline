import asyncio
import os
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo

import jwt
from httpx2 import ASGITransport, AsyncClient
from livekit.agents import llm
from livekit.agents.voice import CloseEvent, CloseReason
from sqlalchemy import text

from apps.backend.main import app
from apps.backend.voice_scope import HEADER, ROOM_PREFIX, issue_voice_scope, verify_voice_scope
from apps.voice_agent.appointment_agent import AppointmentAgent
from apps.voice_agent.conversation_history import ConversationHistory

PASSWORD = "Example local password 2026"
NEW_PASSWORD = "A different local password 2026"
SETUP = {
    "name": "Example Workspace", "timezone": "Asia/Kolkata", "service": "Consultation",
    "resource": "Meeting room", "duration_minutes": 30, "slot_minutes": 15,
    "days": [0, 2, 4], "opens_at": "09:00", "closes_at": "17:00",
}


@unittest.skipUnless(os.getenv("DESKLINE_TEST_DATABASE_URL"), "Requires a migrated test PostgreSQL database")
class AccountsTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        env = patch.dict(os.environ, {
            "DATABASE_URL": os.environ["DESKLINE_TEST_DATABASE_URL"],
            "AUTH_LOCAL_OUTBOX": "1",
            "AUTH_SMTP_HOST": "",
            "DESKLINE_PUBLIC_ORIGIN": "http://127.0.0.1:3000",
        })
        env.start()
        self.addCleanup(env.stop)
        lifespan = app.router.lifespan_context(app)
        await lifespan.__aenter__()
        self.addAsyncCleanup(lifespan.__aexit__, None, None, None)
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)
        self.emails = []
        self.addAsyncCleanup(self.clean_accounts)

    async def clean_accounts(self):
        async with app.state.appointment_engine.begin() as conn:
            for email in self.emails:
                selected = await conn.execute(text("""
                    SELECT m.business_id FROM business_memberships m JOIN account_users u ON u.id=m.user_id
                    WHERE u.email=:email
                """), {"email": email})
                for business_id in selected.scalars().all():
                    await conn.execute(text("""
                        DELETE FROM calendar_outbox WHERE appointment_id IN (
                            SELECT id FROM appointments WHERE business_id=:id
                        )
                    """), {"id": business_id})
                    for table in ("appointment_requests", "appointments", "services", "resources", "working_hours"):
                        await conn.execute(text(f"DELETE FROM {table} WHERE business_id=:id"), {"id": business_id})
                    await conn.execute(text("DELETE FROM businesses WHERE id=:id"), {"id": business_id})
                await conn.execute(text("DELETE FROM account_users WHERE email=:email"), {"email": email})

    async def signup(self):
        email = f"deskline-{uuid4().hex}@example.com"
        self.emails.append(email)
        response = await self.client.post("/api/auth/sign-up", json={
            "display_name": "Example Operator", "email": email, "password": PASSWORD,
        })
        self.assertEqual(response.status_code, 201, response.text)
        return email, {"Authorization": "Bearer " + response.json()["session_token"]}

    async def test_workspace_requires_login_and_is_scoped(self):
        self.assertEqual((await self.client.get("/api/workspace")).status_code, 401)
        _, first = await self.signup()
        self.assertIsNone((await self.client.get("/api/workspace", headers=first)).json()["business"])
        invalid = await self.client.post("/api/workspace/onboarding", headers=first, json={**SETUP, "timezone": "Invalid/Zone"})
        self.assertEqual(invalid.status_code, 422)
        results = await asyncio.gather(*[
            self.client.post("/api/workspace/onboarding", headers=first, json=SETUP) for _ in range(2)
        ])
        self.assertEqual(sorted(x.status_code for x in results), [201, 409])
        workspace = (await self.client.get("/api/workspace", headers=first)).json()
        self.assertEqual(workspace["business"]["resources"], ["Meeting room"])
        self.assertEqual([hour["weekday"] for hour in workspace["business"]["hours"]], [0, 2, 4])
        _, second = await self.signup()
        self.assertEqual((await self.client.get("/api/business", headers=second)).status_code, 403)
        self.assertEqual((await self.client.get("/api/business", headers=first)).json()["name"], SETUP["name"])
        created = await self.client.post("/api/workspace/onboarding", headers=second, json={**SETUP, "name": "Another Business"})
        self.assertEqual(created.status_code, 201, created.text)
        self.assertEqual((await self.client.get("/api/business", headers=second)).json()["name"], "Another Business")

    async def test_workspace_voice_scope_only_grants_the_calling_business(self):
        _, owner = await self.signup()
        _, other = await self.signup()
        path = "/api/voice/workspace-token"
        self.assertEqual((await self.client.post(path)).status_code, 401)
        self.assertEqual((await self.client.post(path, headers=owner, json={"save_transcript": True})).status_code, 403)
        livekit_secret = "deskline-livekit-unit-test-secret"
        worker_key = "deskline-workspace-voice-unit-test-key"
        for auth, name in ((owner, "First Business"), (other, "Second Business")):
            setup = await self.client.post("/api/workspace/onboarding", headers=auth, json={**SETUP, "name": name})
            self.assertEqual(setup.status_code, 201, setup.text)
        with patch.dict(os.environ, {
            "LIVEKIT_URL": "wss://deskline.example.test", "LIVEKIT_API_KEY": "deskline-test",
            "LIVEKIT_API_SECRET": livekit_secret, "DESKLINE_APPOINTMENT_API_KEY": worker_key,
            "DESKLINE_BUSINESS_SLUG": "wrong-business",
        }):
            rooms = set()
            for auth, name in ((owner, "First Business"), (other, "Second Business")):
                # A caller-supplied business selector must have no effect on room dispatch.
                response = await self.client.post(path, headers=auth, json={"business": "wrong-business", "save_transcript": True})
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.headers["cache-control"], "no-store")
                claims = jwt.decode(response.json()["participant_token"], livekit_secret, algorithms=["HS256"])
                room = claims["video"]["room"]
                rooms.add(room)
                scope = claims["roomConfig"]["agents"][0]["metadata"]
                with self.assertRaises(jwt.InvalidTokenError):
                    verify_voice_scope(scope, worker_key, room=room + "-other")
                self.assertEqual((await self.client.get("/api/business", headers={**auth, HEADER: scope})).status_code, 401)
                worker = {"Authorization": f"Bearer {worker_key}", HEADER: scope}
                selected = await self.client.get("/api/business", headers=worker)
                self.assertEqual(selected.status_code, 200, selected.text)
                self.assertEqual(selected.json()["name"], name)
                self.assertEqual((await self.client.get("/api/business", headers={**worker, HEADER: "invalid"})).status_code, 401)
            self.assertEqual(len(rooms), 2)

    async def test_settings_preferences_retention_and_session_controls(self):
        owner_email, owner = await self.signup()
        _, other = await self.signup()
        for auth, name in ((owner, "Settings Test Business"), (other, "Independent Test Business")):
            response = await self.client.post("/api/workspace/onboarding", headers=auth, json={**SETUP, "name": name})
            self.assertEqual(response.status_code, 201, response.text)

        self.assertEqual((await self.client.get("/api/settings")).status_code, 401)
        for route, body in (
            ("profile", {"display_name": "Settings Operator"}),
            ("business", {"name": "Updated Settings Business", "timezone": "UTC"}),
            ("notifications", {"notify_appointments": False, "notify_call_failures": True}),
        ):
            saved = await self.client.put(f"/api/settings/{route}", headers=owner, json=body)
            self.assertEqual(saved.status_code, 204, saved.text)
        self.assertEqual((await self.client.get("/api/workspace", headers=owner)).json()["account"]["name"], "Settings Operator")

        owner_call, other_call = uuid4(), uuid4()
        async with app.state.appointment_engine.begin() as conn:
            for name, call in (("Updated Settings Business", owner_call), ("Independent Test Business", other_call)):
                await conn.execute(text("""
                    INSERT INTO conversations (id, business_id, started_at, ended_at, status, transcript_truncated, tool_log_truncated)
                    SELECT :id, id, now() - interval '8 days', now() - interval '8 days' + interval '1 minute',
                        'completed', false, false FROM businesses WHERE name=:name
                """), {"name": name, "id": call})
                await conn.execute(text("""
                    INSERT INTO conversation_messages (conversation_id, position, recorded_at, role, content, interrupted)
                    VALUES (:id, 0, now() - interval '8 days', 'user', 'Sample retained text', false)
                """), {"id": call})
            await conn.execute(text("""
                INSERT INTO conversations (id, business_id, started_at, ended_at, status, transcript_truncated, tool_log_truncated)
                SELECT :id, id, now() - interval '1 minute', now(), 'failed', false, false
                FROM businesses WHERE name='Updated Settings Business'
            """), {"id": uuid4()})

        settings = (await self.client.get("/api/settings", headers=owner)).json()
        self.assertEqual(settings["business"]["timezone"], "UTC")
        self.assertFalse(settings["notifications"]["notify_appointments"])
        self.assertEqual([item["title"] for item in settings["notifications"]["recent"]], ["Call failed"])
        options = {"notify_appointments": False, "notify_call_failures": False}
        self.assertEqual((await self.client.put("/api/settings/notifications", headers=owner, json=options)).status_code, 204)
        self.assertEqual((await self.client.get("/api/settings", headers=owner)).json()["notifications"]["recent"], [])
        self.assertTrue((await self.client.get("/api/settings", headers=other)).json()["notifications"]["notify_appointments"])

        retention = "/api/settings/transcript-retention"
        self.assertEqual((await self.client.put(retention, headers=owner, json={"retention_days": 7})).status_code, 422)
        saved = await self.client.put(retention, headers=owner, json={"retention_days": 7, "confirm_expiry": True})
        self.assertEqual(saved.status_code, 204, saved.text)
        details = (await self.client.get(f"/api/conversations/{owner_call}", headers=owner)).json()
        self.assertTrue(details["transcript_expired"])
        self.assertEqual(details["messages"], [])
        other_details = (await self.client.get(f"/api/conversations/{other_call}", headers=other)).json()
        self.assertEqual(len(other_details["messages"]), 1)
        self.assertEqual((await self.client.put(retention, headers=owner, json={"retention_days": None})).status_code, 204)
        self.assertTrue((await self.client.get(f"/api/conversations/{owner_call}", headers=owner)).json()["transcript_expired"])

        second_sign_in = await self.client.post("/api/auth/sign-in", json={"email": owner_email, "password": PASSWORD})
        second = {"Authorization": "Bearer " + second_sign_in.json()["session_token"]}
        out = await self.client.post("/api/auth/sign-out-other-sessions", headers=owner)
        self.assertEqual(out.status_code, 204, out.text)
        self.assertEqual((await self.client.get("/api/workspace", headers=second)).status_code, 401)
        self.assertEqual((await self.client.get("/api/workspace", headers=owner)).status_code, 200)
        path = "/api/auth/change-password"
        rejected = await self.client.post(path, headers=owner, json={"current_password": "incorrect", "new_password": NEW_PASSWORD})
        self.assertEqual(rejected.status_code, 400)
        changed = await self.client.post(path, headers=owner, json={"current_password": PASSWORD, "new_password": NEW_PASSWORD})
        self.assertEqual(changed.status_code, 204, changed.text)
        self.assertEqual((await self.client.get("/api/workspace", headers=owner)).status_code, 401)
        self.assertEqual((await self.client.post("/api/auth/sign-in", json={"email": owner_email, "password": NEW_PASSWORD})).status_code, 200)

    async def test_knowledge_retrieval_is_scoped_and_tracks_edits(self):
        first_email, first = await self.signup()
        _, other = await self.signup()
        for auth in (first, other):
            result = await self.client.post("/api/workspace/onboarding", headers=auth, json=SETUP)
            self.assertEqual(result.status_code, 201, result.text)
        base = "/api/knowledge"
        self.assertEqual((await self.client.get(base)).status_code, 401)
        for auth, answer in ((first, "Use the blue garage."), (other, "Use the red garage.")):
            faq = await self.client.post(f"{base}/faqs", headers=auth, json={"question": "Where can visitors park?", "answer": answer})
            self.assertEqual(faq.status_code, 201, faq.text)
            if auth == first:
                faq_id = faq.json()["id"]
        document = {"filename": "visitor-guide.md", "content": "Welcome to the office. " * 180 + "Bicycle storage is behind the reception desk."}
        uploaded = await self.client.post(f"{base}/documents", headers=first, json=document)
        self.assertEqual(uploaded.status_code, 201, uploaded.text)
        document_id = uploaded.json()["id"]
        invalid = await self.client.post(f"{base}/documents", headers=first, json={**document, "filename": "guide.exe"})
        self.assertEqual(invalid.status_code, 422)
        self.assertEqual((await self.client.delete(f"{base}/sources/{document_id}", headers=other)).status_code, 404)
        self.assertEqual((await self.client.get(f"{base}/search", headers=first, params={"q": "park"})).status_code, 401)
        async with app.state.appointment_engine.connect() as conn:
            slug = (await conn.execute(text("""
                SELECT b.slug FROM businesses b JOIN business_memberships m ON m.business_id=b.id
                JOIN account_users u ON u.id=m.user_id WHERE u.email=:email
            """), {"email": first_email})).scalar_one()
        key = "deskline-knowledge-unit-test-worker-key"
        scope = issue_voice_scope(key, f"{ROOM_PREFIX}{uuid4().hex}", slug)
        with patch.dict(os.environ, {"DESKLINE_APPOINTMENT_API_KEY": key, "DESKLINE_BUSINESS_SLUG": slug}):
            worker = {"Authorization": f"Bearer {key}", HEADER: scope}
            async def search(q):
                result = await self.client.get(f"{base}/search", headers=worker, params={"q": q})
                self.assertEqual(result.status_code, 200, result.text)
                return [hit["content"] for hit in result.json()["matches"]]

            self.assertEqual((await self.client.get(f"{base}/search", headers={"Authorization": f"Bearer {key}"},
                                                    params={"q": "park"})).status_code, 401)
            self.assertEqual(await search("parking"), ["Use the blue garage."])
            self.assertTrue(any("behind the reception desk" in hit for hit in await search("bicycle storage")))
            self.assertEqual(await search("snowshoes"), [])
            self.assertEqual((await self.client.put(f"{base}/faqs/{faq_id}", headers=first,
                json={"question": "Where can visitors park?", "answer": "Use the east lot."})).status_code, 204)
            self.assertEqual(await search("parking"), ["Use the east lot."])
            self.assertEqual((await self.client.delete(f"{base}/sources/{document_id}", headers=first)).status_code, 204)
            self.assertEqual(await search("bicycle storage"), [])

    async def test_agent_settings_update_booking_rules_and_the_voice_business(self):
        _, owner = await self.signup()
        _, other = await self.signup()
        for auth in (owner, other):
            self.assertEqual((await self.client.post("/api/workspace/onboarding", headers=auth, json=SETUP)).status_code, 201)
        start_day = datetime.now(ZoneInfo(SETUP["timezone"])).date() + timedelta(days=7)
        while start_day.weekday() not in SETUP["days"]:
            start_day += timedelta(days=1)
        day = start_day.isoformat()
        slot = (await self.client.get("/api/availability", headers=owner,
                                      params={"day": day, "service": "service"})).json()["slots"][0]
        booked = await self.client.post("/api/appointments", headers={**owner, "Idempotency-Key": "before-settings"}, json={
            "service": "service", "resource": slot["resource"], "starts_at": slot["starts_at"],
            "customer_name": "Sample Caller", "confirmed": True,
        })
        self.assertEqual(booked.status_code, 201, booked.text)
        patch_body = {
            "name": "Cedar Consulting", "timezone": "UTC", "slot_minutes": 20,
            "services": [
                {"slug": "service", "name": "Consultation", "duration_minutes": 45},
                {"slug": "planning", "name": "Planning session", "duration_minutes": 60},
            ],
            "hours": [{"weekday": start_day.weekday(), "opens_at": "11:00", "closes_at": "14:00"}],
        }
        path = "/api/workspace/agent-settings"
        self.assertEqual((await self.client.put(path, json=patch_body)).status_code, 401)
        self.assertEqual((await self.client.put(path, headers=owner, json={**patch_body, "timezone": "Invalid/Zone"})).status_code, 422)
        self.assertEqual((await self.client.put(path, headers=owner, json={**patch_body, "hours": patch_body["hours"] * 2})).status_code, 422)
        self.assertEqual((await self.client.put(path, headers=owner, json={**patch_body, "services": patch_body["services"][1:]})).status_code, 409)
        for _ in range(2):
            saved = await self.client.put(path, headers=owner, json=patch_body)
            self.assertEqual(saved.status_code, 204, saved.text)

        profile = (await self.client.get("/api/workspace", headers=owner)).json()["business"]
        self.assertEqual((profile["name"], profile["timezone"], profile["slot_minutes"]), ("Cedar Consulting", "UTC", 20))
        self.assertEqual(profile["services"], patch_body["services"])
        self.assertEqual((await self.client.get("/api/workspace", headers=other)).json()["business"]["name"], SETUP["name"])
        slots = (await self.client.get("/api/availability", headers=owner,
                                       params={"day": day, "service": "planning"})).json()["slots"]
        self.assertIn("T11:00:00", slots[0]["starts_at"])
        self.assertIn("T12:00:00", slots[0]["ends_at"])
        self.assertIn("T11:20:00", slots[1]["starts_at"])
        closed = (await self.client.get("/api/availability", headers=owner,
            params={"day": (start_day + timedelta(days=1)).isoformat(), "service": "planning"})).json()
        self.assertEqual(closed["slots"], [])
        ref = booked.json()["reference"]
        existing = (await self.client.get(f"/api/appointments/{ref}", headers=owner)).json()
        for field in ("starts_at", "ends_at"):
            self.assertEqual(datetime.fromisoformat(existing[field]), datetime.fromisoformat(booked.json()[field]))

        async with app.state.appointment_engine.connect() as conn:
            slug = (await conn.execute(text("SELECT slug FROM businesses WHERE name='Cedar Consulting'"))).scalar_one()
        key = "deskline-workspace-voice-unit-test-key"
        voice_scope = issue_voice_scope(key, f"{ROOM_PREFIX}{uuid4().hex}", slug)
        with patch.dict(os.environ, {"DESKLINE_APPOINTMENT_API_KEY": key}):
            voice_business = await self.client.get("/api/business", headers={"Authorization": f"Bearer {key}", HEADER: voice_scope})
        self.assertEqual(voice_business.status_code, 200, voice_business.text)
        voice = AppointmentAgent(self.client, voice_business.json())
        self.assertIn("Cedar Consulting", voice.instructions)
        self.assertIn("Planning session", voice.instructions)
        self.assertIn("11:00", voice.instructions)

        identity = {"name": "Cedar Studio", "timezone": "America/New_York"}
        updated = await self.client.put("/api/settings/business", headers=owner, json=identity)
        self.assertEqual(updated.status_code, 204, updated.text)
        schedule = {**patch_body, "slot_minutes": 15}
        del schedule["name"], schedule["timezone"]
        saved = await self.client.put(path, headers=owner, json=schedule)
        self.assertEqual(saved.status_code, 204, saved.text)
        profile = (await self.client.get("/api/workspace", headers=owner)).json()["business"]
        self.assertEqual((profile["name"], profile["timezone"], profile["slot_minutes"]),
                         (identity["name"], identity["timezone"], 15))

    async def test_call_archive_is_consented_idempotent_and_private(self):
        _, owner = await self.signup()
        _, other = await self.signup()
        for auth in (owner, other):
            self.assertEqual((await self.client.post("/api/workspace/onboarding", headers=auth, json=SETUP)).status_code, 201)
        secret = "deskline-livekit-unit-test-secret"
        key = "deskline-workspace-voice-unit-test-key"
        with patch.dict(os.environ, {
            "LIVEKIT_URL": "wss://deskline.example.test", "LIVEKIT_API_KEY": "deskline-test",
            "LIVEKIT_API_SECRET": secret, "DESKLINE_APPOINTMENT_API_KEY": key,
        }):
            token_path = "/api/voice/workspace-token"
            rejected = await self.client.post(token_path, headers=owner, json={"save_transcript": False})
            self.assertEqual(rejected.status_code, 422)
            token = await self.client.post(token_path, headers=owner, json={"save_transcript": True})
            self.assertEqual(token.status_code, 200, token.text)
            claims = jwt.decode(token.json()["participant_token"], secret, algorithms=["HS256"])
            call_id = claims["video"]["room"].removeprefix("deskline-workspace-")
            scope = claims["roomConfig"]["agents"][0]["metadata"]
            worker = {"Authorization": f"Bearer {key}", HEADER: scope}
            history = ConversationHistory(call_id, "http://test", worker)
            history.add_message(llm.ChatMessage(role="system", content=["Private system instructions"]))
            history.add_message(llm.ChatMessage(role="user", content=["Is a consultation available?"]))
            history.add_message(llm.ChatMessage(role="assistant", content=["Yes, there is an opening."]))
            history.add_tool("check_availability", "finished")
            history.add_tool("book_appointment", "finished")
            history.add_tool("cancel_appointment", "failed")
            history.add_reply_latency(200)
            history.add_reply_latency(600)
            close = CloseEvent(reason=CloseReason.PARTICIPANT_DISCONNECTED)
            with patch("apps.voice_agent.conversation_history.AsyncClient", side_effect=lambda **kwargs: AsyncClient(
                transport=ASGITransport(app=app), **kwargs,
            )):
                history.close(close)
                await history.flush()
                await history.save("failed", history.started_at)

            detail_path = f"/api/conversations/{call_id}"
            detail = await self.client.get(detail_path, headers=owner)
            self.assertEqual(detail.status_code, 200, detail.text)
            self.assertEqual(detail.headers["cache-control"], "no-store")
            call = detail.json()
            self.assertEqual(call["status"], "completed")
            self.assertEqual([item["role"] for item in call["messages"]], ["user", "assistant"])
            self.assertEqual(call["messages"][0]["content"], "Is a consultation available?")
            self.assertEqual([(row["name"], row["status"]) for row in call["tools"]], [
                ("check_availability", "finished"), ("book_appointment", "finished"), ("cancel_appointment", "failed"),
            ])
            self.assertEqual((await self.client.get(detail_path, headers=other)).status_code, 404)
            self.assertEqual((await self.client.get(detail_path, headers=worker)).status_code, 401)
            self.assertEqual((await self.client.get("/api/conversations", headers=other)).json()["conversations"], [])
            calls = (await self.client.get("/api/conversations", headers=owner)).json()["conversations"]
            self.assertEqual([row["id"] for row in calls], [call["id"]])
            self.assertNotIn("messages", calls[0])
            analytics = await self.client.get("/api/analytics?days=7", headers=owner)
            self.assertEqual(analytics.status_code, 200, analytics.text)
            self.assertEqual(analytics.headers["cache-control"], "no-store")
            metrics = analytics.json()
            self.assertEqual(metrics["summary"], {
                "calls": 1, "ended": 1, "failed": 0, "interrupted": 0, "replies": 2,
                "average_ms": 400, "median_ms": 400, "p95_ms": 580, "tasks": 2, "completed_tasks": 1,
            })
            self.assertEqual(len(metrics["daily"]), 7)
            self.assertEqual(metrics["daily"][-1]["calls"], 1)
            self.assertIsNone(metrics["daily"][0]["median_ms"])
            empty = (await self.client.get("/api/analytics?days=30", headers=other)).json()
            self.assertEqual(len(empty["daily"]), 30)
            self.assertEqual(empty["summary"]["calls"], 0)
            self.assertEqual(empty["summary"]["tasks"], 0)
            self.assertIsNone(empty["summary"]["p95_ms"])
            self.assertEqual((await self.client.get("/api/analytics", headers=worker)).status_code, 401)

            snapshot = {
                "started_at": call["started_at"], "ended_at": call["ended_at"], "status": "completed",
                "transcript_truncated": False, "tool_log_truncated": False, "messages": [], "tools": [],
            }
            self.assertEqual((await self.client.put(f"/api/internal/conversations/{call_id}", json=snapshot,
                                                  headers={**owner, HEADER: scope})).status_code, 401)
            self.assertEqual((await self.client.put(f"/api/internal/conversations/{uuid4()}", json=snapshot,
                                                  headers=worker)).status_code, 401)

    async def test_reset_token_is_single_use_and_revokes_sessions(self):
        email, session = await self.signup()
        with patch("apps.backend.accounts.send_password_reset") as mail:
            found = await self.client.post("/api/auth/forgot-password", json={"email": email})
            missing = await self.client.post("/api/auth/forgot-password", json={"email": "absent-account@example.com"})
            self.assertEqual(found.json(), missing.json())
            self.assertEqual(mail.call_count, 1)
            token = mail.call_args.args[2]
        body = {"token": token, "password": NEW_PASSWORD}
        self.assertEqual((await self.client.post("/api/auth/reset-password", json=body)).status_code, 204)
        self.assertEqual((await self.client.post("/api/auth/reset-password", json=body)).status_code, 400)
        self.assertEqual((await self.client.get("/api/workspace", headers=session)).status_code, 401)
        wrong = await self.client.post("/api/auth/sign-in", json={"email": email, "password": PASSWORD})
        self.assertEqual(wrong.status_code, 401)
        valid = await self.client.post("/api/auth/sign-in", json={"email": email.upper(), "password": NEW_PASSWORD})
        self.assertEqual(valid.status_code, 200, valid.text)
        auth = {"Authorization": "Bearer " + valid.json()["session_token"]}
        self.assertEqual((await self.client.post("/api/auth/sign-out", headers=auth)).status_code, 204)
        self.assertEqual((await self.client.get("/api/workspace", headers=auth)).status_code, 401)

    async def test_appointment_list_and_changes_stay_in_the_signed_in_workspace(self):
        _, owner = await self.signup()
        _, other = await self.signup()
        for headers in (owner, other):
            setup = await self.client.post("/api/workspace/onboarding", headers=headers, json=SETUP)
            self.assertEqual(setup.status_code, 201, setup.text)
        day = datetime.now(ZoneInfo(SETUP["timezone"])).date() + timedelta(days=7)
        while day.weekday() not in SETUP["days"]:
            day += timedelta(days=1)
        params = {"start": day.isoformat(), "end": (day + timedelta(days=1)).isoformat()}
        slots = (await self.client.get("/api/availability", headers=owner,
                 params={"day": day.isoformat(), "service": "service"})).json()["slots"]
        first, second = slots[:2]
        booking = await self.client.post("/api/appointments", headers={**owner, "Idempotency-Key": "test-book"}, json={
            "service": "service", "customer_name": "Example Caller", "resource": first["resource"],
            "starts_at": first["starts_at"], "confirmed": True,
        })
        self.assertEqual(booking.status_code, 201, booking.text)
        ref = booking.json()["reference"]
        initial = await self.client.get("/api/appointments", headers=owner, params=params)
        self.assertEqual(initial.status_code, 200, initial.text)
        self.assertEqual([(row["customer_name"], row["calendar_status"]) for row in initial.json()["appointments"]],
                         [("Example Caller", "pending")])
        self.assertEqual((await self.client.get("/api/appointments", headers=other, params=params)).json()["appointments"], [])
        upcoming = await self.client.get("/api/appointments/upcoming", headers=owner)
        self.assertEqual(upcoming.status_code, 200, upcoming.text)
        self.assertEqual([item["reference"] for item in upcoming.json()["appointments"]], [ref])
        self.assertEqual((await self.client.get("/api/appointments/upcoming", headers=other)).json()["appointments"], [])
        self.assertEqual((await self.client.get(f"/api/appointments/{ref}", headers=other)).status_code, 404)
        moving = await self.client.get("/api/availability", headers=owner,
                                      params={"day": day.isoformat(), "service": "service", "moving": ref})
        self.assertIn(second, moving.json()["slots"])
        moved = await self.client.patch(f"/api/appointments/{ref}", headers={**owner, "Idempotency-Key": "test-move"},
                                        json={"starts_at": second["starts_at"], "resource": second["resource"], "confirmed": True})
        self.assertEqual(moved.status_code, 200, moved.text)
        self.assertEqual(moved.json()["starts_at"], second["starts_at"])
        async with app.state.appointment_engine.begin() as conn:
            await conn.execute(text("""
                UPDATE calendar_outbox SET completed_at=now() WHERE id=(
                    SELECT max(o.id) FROM calendar_outbox o JOIN appointments a ON a.id=o.appointment_id
                    WHERE a.reference=:ref
                )
            """), {"ref": ref})
        synced = await self.client.get("/api/appointments", headers=owner, params=params)
        self.assertEqual(synced.json()["appointments"][0]["calendar_status"], "synced")
        cancelled = await self.client.request("DELETE", f"/api/appointments/{ref}", headers={**owner, "Idempotency-Key": "test-cancel"},
                                            json={"confirmed": True})
        self.assertEqual(cancelled.status_code, 200, cancelled.text)
        latest = (await self.client.get("/api/appointments", headers=owner, params=params)).json()["appointments"][0]
        self.assertEqual((latest["status"], latest["calendar_status"]), ("cancelled", "pending"))
        self.assertEqual((await self.client.get("/api/appointments/upcoming", headers=owner)).json()["appointments"], [])

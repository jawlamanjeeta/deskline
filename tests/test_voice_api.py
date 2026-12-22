import os
import unittest
from unittest.mock import patch

import jwt
from httpx2 import ASGITransport, AsyncClient, ConnectError, MockTransport, Response

from apps.backend.main import app
from apps.backend.voice_status import worker_status

LIVEKIT_CONFIG = {
    "LIVEKIT_URL": "wss://deskline.example.test",
    "LIVEKIT_API_KEY": "deskline-test-key",
    "LIVEKIT_API_SECRET": "deskline-test-secret-not-for-production",
}


class VoiceApiTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)

    async def test_health_and_missing_credentials(self) -> None:
        self.assertEqual((await self.client.get("/health")).json(), {"status": "ok"})
        with patch.dict(os.environ, dict.fromkeys(LIVEKIT_CONFIG, "")):
            response = await self.client.post("/api/voice/token", json={})
        self.assertEqual(response.status_code, 503)

    async def test_rejects_non_json_token_requests(self) -> None:
        response = await self.client.post("/api/voice/token", data={"request": "token"})
        self.assertEqual(response.status_code, 415)

    async def test_worker_health_reports_probe_results(self) -> None:
        for code, expected in ((200, "healthy"), (503, "unhealthy"), (404, "unchecked"), (None, "unreachable")):
            with self.subTest(code=code):
                def probe(request):
                    self.assertEqual(str(request.url), "http://worker.example.test:8081/")
                    if code is None:
                        raise ConnectError("worker unavailable", request=request)
                    return Response(code)

                with (patch.dict(os.environ, {"DESKLINE_VOICE_HEALTH_URL": "http://worker.example.test:8081/"}),
                      patch("apps.backend.voice_status.AsyncClient", side_effect=lambda **options: AsyncClient(
                          transport=MockTransport(probe), **options))):
                    self.assertEqual(await worker_status(), expected)
        self.assertEqual((await self.client.get("/api/voice/status")).status_code, 401)

    async def test_issues_isolated_microphone_tokens_with_explicit_dispatch(self) -> None:
        with patch.dict(os.environ, LIVEKIT_CONFIG):
            first = await self.client.post("/api/voice/token", json={})
            second = await self.client.post("/api/voice/token", json={})

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.headers["cache-control"], "no-store")
        self.assertEqual(first.json()["server_url"], LIVEKIT_CONFIG["LIVEKIT_URL"])
        claims = self.decode_token(first.json()["participant_token"])
        other = self.decode_token(second.json()["participant_token"])

        video = claims["video"]
        self.assertTrue(video["roomJoin"])
        self.assertTrue(video["canSubscribe"])
        self.assertFalse(video["canPublishData"])
        self.assertEqual(video["canPublishSources"], ["microphone"])
        self.assertEqual(claims["roomConfig"]["agents"][0]["agentName"], "deskline")
        self.assertLessEqual(claims["exp"] - claims["nbf"], 300)
        self.assertNotEqual(claims["sub"], other["sub"])
        self.assertNotEqual(video["room"], other["video"]["room"])

    @staticmethod
    def decode_token(token: str) -> dict:
        return jwt.decode(
            token,
            LIVEKIT_CONFIG["LIVEKIT_API_SECRET"],
            algorithms=["HS256"],
            issuer=LIVEKIT_CONFIG["LIVEKIT_API_KEY"],
        )

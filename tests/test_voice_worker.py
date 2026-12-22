import unittest
from unittest.mock import AsyncMock, Mock, patch

from livekit import rtc

from apps.voice_agent.agent import voice_session


class VoiceWorkerTest(unittest.IsolatedAsyncioTestCase):
    async def test_room_join_error_shuts_down_without_starting_a_session(self):
        ctx = Mock()
        ctx.job.room.name = "deskline-test-room"
        ctx.connect = AsyncMock(side_effect=rtc.ConnectError("Signaling unavailable"))

        with patch("apps.voice_agent.agent.AgentSession") as session:
            await voice_session(ctx)

        ctx.shutdown.assert_called_once_with(reason="LiveKit room connection failed")
        session.assert_not_called()

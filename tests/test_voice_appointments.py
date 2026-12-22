import json
import unittest
from unittest.mock import Mock, PropertyMock, patch

from httpx2 import AsyncClient, MockTransport, Response
from livekit.agents import Agent, StopResponse, llm

from apps.voice_agent.appointment_agent import AppointmentAgent, WorkspaceAppointmentAgent


class VoiceAppointmentTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.calls = []

        def backend(request):
            self.calls.append(request)
            return Response(201, json={
                "reference": "0123456789abcdef", "status": "booked",
                "starts_at": "2027-01-05T09:00:00+05:30",
            })

        client = AsyncClient(base_url="http://test", transport=MockTransport(backend))
        self.addAsyncCleanup(client.aclose)
        self.agent = AppointmentAgent(client, {"name": "Test Business", "timezone": "Asia/Kolkata"})
        self.speech = Mock(interrupted=False)
        self.speech.done.return_value = True
        self.speech.exception.return_value = None
        self.session = Mock()
        self.session.say.return_value = self.speech
        session_property = patch.object(Agent, "session", new_callable=PropertyMock)
        session_property.start().return_value = self.session
        self.addCleanup(session_property.stop)

    def propose(self):
        self.agent.propose("Book the Tuesday visit at nine?", "POST", "/api/appointments", {
            "service": "visit", "resource": "room", "customer_name": "Example",
            "starts_at": "2027-01-05T09:00:00+05:30",
        })

    async def say(self, words):
        await self.agent.on_user_turn_completed(
            llm.ChatContext(), llm.ChatMessage(role="user", content=[words]),
        )

    async def test_proposal_and_repeated_confirmation_only_submit_once(self):
        self.propose()
        self.assertEqual(self.calls, [])
        with self.assertRaises(StopResponse):
            await self.say("Yes, please.")
        await self.say("Yes.")
        self.assertEqual(len(self.calls), 1)
        self.assertTrue(json.loads(self.calls[0].content)["confirmed"])
        self.assertIn("idempotency-key", self.calls[0].headers)

    async def test_correction_clears_an_old_proposal(self):
        self.propose()
        await self.say("Actually, make it Wednesday.")
        await self.say("Yes.")
        self.assertEqual(self.calls, [])

    async def test_interrupted_readback_cannot_confirm_a_change(self):
        self.speech.interrupted = True
        self.propose()
        with self.assertRaises(StopResponse):
            await self.say("Yes.")
        self.assertEqual(self.calls, [])

    async def test_knowledge_tool_joins_search_keywords(self):
        agent = WorkspaceAppointmentAgent(self.agent.client, {"name": "Test Business", "timezone": "Asia/Kolkata"})

        await agent.search_business_knowledge(keywords=["parking", "visitors"])

        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.calls[0].url.path, "/api/knowledge/search")
        self.assertEqual(self.calls[0].url.params["q"], "parking visitors")

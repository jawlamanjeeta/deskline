import asyncio
import json
import os
import unittest
from unittest.mock import patch

from google.genai import types
from livekit.agents import function_tool, llm

from apps.voice_agent.llm_provider import GEMINI_MODEL, LLMSettings


@function_tool
async def lookup_hours(day: str) -> str:
    """Look up opening hours for the requested day."""
    return f"{day}: 10 a.m. to 6 p.m."


class LLMSettingsTest(unittest.TestCase):
    def test_defaults_to_gemini_and_uses_only_its_key(self) -> None:
        with patch.dict(os.environ, {"GROQ_API_KEY": "test-groq-key"}, clear=True):
            settings = LLMSettings.from_env()
            self.assertEqual(settings.model, GEMINI_MODEL)
            self.assertEqual(settings.key_variable, "GOOGLE_API_KEY")
            with self.assertRaisesRegex(ValueError, "Set GOOGLE_API_KEY"):
                settings.create()

    def test_supports_an_explicit_provider_and_model(self) -> None:
        with patch.dict(os.environ, {"LLM_PROVIDER": "Groq", "LLM_MODEL": "override"}, clear=True):
            settings = LLMSettings.from_env()
        self.assertEqual(settings.provider, "groq")
        self.assertEqual(settings.model, "override")
        self.assertEqual(settings.key_variable, "GROQ_API_KEY")

    def test_rejects_unknown_provider(self) -> None:
        with patch.dict(os.environ, {"LLM_PROVIDER": "unknown"}, clear=True):
            with self.assertRaisesRegex(ValueError, "LLM_PROVIDER"):
                LLMSettings.from_env()


class GeminiStreamingTest(unittest.IsolatedAsyncioTestCase):
    async def test_worker_job_thread_can_create_gemini(self) -> None:
        async def create_in_job():
            model = LLMSettings.from_env().create()
            try:
                self.assertEqual(type(model).__module__, "livekit.plugins.google.llm")
            finally:
                await model.aclose()

        with patch.dict(os.environ, {"GOOGLE_API_KEY": "test-google-key"}, clear=True):
            await asyncio.to_thread(lambda: asyncio.run(create_in_job()))

    async def test_streams_text_and_structured_tool_calls(self) -> None:
        with patch.dict(os.environ, {"GOOGLE_API_KEY": "test-google-key"}, clear=True):
            model = LLMSettings.from_env().create()
        self.addAsyncCleanup(model.aclose)
        self.assertEqual(type(model).__module__, "livekit.plugins.google.llm")
        self.assertFalse(model._client.vertexai)

        requests = []

        async def generate_content_stream(*, model, contents, config):
            requests.append((model, config))
            if config.tools:
                parts = [
                    types.Part(
                        function_call=types.FunctionCall(name="lookup_hours", args={"day": "Friday"}),
                        thought_signature=b"test-signature",
                    )
                ]
            else:
                parts = [types.Part(text="Hello"), types.Part(text=" there.")]

            async def responses():
                for index, part in enumerate(parts):
                    yield types.GenerateContentResponse(
                        candidates=[
                            types.Candidate(
                                content=types.Content(role="model", parts=[part]),
                                finish_reason=types.FinishReason.STOP if index == len(parts) - 1 else None,
                            )
                        ]
                    )

            return responses()

        chat = llm.ChatContext()
        chat.add_message(role="user", content="Hello.")
        with patch.object(model._client.aio.models, "generate_content_stream", generate_content_stream):
            async with model.chat(chat_ctx=chat) as stream:
                text_chunks = [chunk.delta.content async for chunk in stream if chunk.delta]
            chat.add_message(role="user", content="What are the hours on Friday?")
            async with model.chat(chat_ctx=chat, tools=[lookup_hours], tool_choice="required") as stream:
                calls = [call async for chunk in stream if chunk.delta for call in chunk.delta.tool_calls]

        self.assertEqual(text_chunks, ["Hello", " there."])
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0].name, "lookup_hours")
        self.assertEqual(json.loads(calls[0].arguments), {"day": "Friday"})
        self.assertEqual(requests[0][0], GEMINI_MODEL)
        self.assertEqual(requests[0][1].thinking_config.thinking_level.lower(), "minimal")
        self.assertEqual(requests[1][1].tools[0].function_declarations[0].name, "lookup_hours")
        self.assertTrue(requests[1][1].automatic_function_calling.disable)

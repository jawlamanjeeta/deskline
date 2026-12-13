"""LiveKit worker for Deskline's browser voice playground."""

import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from httpx2 import AsyncClient
from livekit.agents import Agent, AgentServer, AgentSession, JobContext, JobProcess, cli, inference, llm
from livekit.agents.voice import ConversationItemAddedEvent
from livekit.plugins import deepgram, elevenlabs, silero

from apps.voice_agent.appointment_agent import AppointmentAgent, BookingApiError, booking_request
from apps.voice_agent.llm_provider import LLMSettings

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

logger = logging.getLogger("deskline.voice")
server = AgentServer()

INSTRUCTIONS = (
    "You are Deskline, a voice receptionist for businesses. "
    "Introduce yourself as Deskline, the receptionist. Keep replies brief and conversational "
    "in English, and focus on business and appointment inquiries. "
    "Use only business details supplied by Deskline's business configuration or tools. "
    "If you lack the business name, services, hours, prices, or availability, say that the "
    "requested information is unavailable in this session. "
    "This playground has no appointment management tools. If asked to book, cancel, or "
    "reschedule, explain that appointments cannot be changed in this session. "
    "Never claim that an appointment was changed. "
    "Do not ask for personal contact details."
)


def prewarm(process: JobProcess) -> None:
    process.userdata["vad"] = silero.VAD.load()


server.setup_fnc = prewarm


@server.rtc_session(agent_name="deskline")
async def voice_session(ctx: JobContext) -> None:
    agent = Agent(instructions=INSTRUCTIONS)
    api_key = os.getenv("DESKLINE_APPOINTMENT_API_KEY", "").strip()
    if api_key:
        client = AsyncClient(
            base_url=os.getenv("DESKLINE_APPOINTMENT_API_URL", "http://127.0.0.1:8000"),
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=4,
        )
        ctx.add_shutdown_callback(client.aclose)
        try:
            business = await booking_request(client, "GET", "/api/business")
        except BookingApiError:
            logger.warning("Appointment API unavailable for room %s", ctx.room.name)
        else:
            agent = AppointmentAgent(client, business)
    session = AgentSession(
        vad=ctx.proc.userdata["vad"],
        turn_handling={
            "turn_detection": inference.TurnDetector(),
            "preemptive_generation": {"enabled": not isinstance(agent, AppointmentAgent)},
        },
        stt=deepgram.STT(model=os.getenv("DEEPGRAM_MODEL", "nova-3"), language="en"),
        llm=LLMSettings.from_env().create(),
        tts=elevenlabs.TTS(
            model=os.getenv("ELEVEN_MODEL", "eleven_flash_v2_5"),
            voice_id=os.getenv("ELEVEN_VOICE_ID") or "hpp4J3VqNfWAUOO0d1Us",
        ),
    )

    @session.on("conversation_item_added")
    def log_turn(event: ConversationItemAddedEvent) -> None:
        item = event.item
        if not isinstance(item, llm.ChatMessage) or item.role != "assistant":
            return
        latency = item.metrics.get("e2e_latency")
        if latency is not None:
            logger.info("voice_reply room=%s e2e_ms=%.0f", ctx.room.name, latency * 1000)

    await session.start(agent=agent, room=ctx.room, record=False)
    await session.say("Hi, this is Deskline. How can I help?")


if __name__ == "__main__":
    try:
        llm_settings = LLMSettings.from_env()
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    required = (
        "LIVEKIT_URL",
        "LIVEKIT_API_KEY",
        "LIVEKIT_API_SECRET",
        "DEEPGRAM_API_KEY",
        llm_settings.key_variable,
        "ELEVEN_API_KEY",
    )
    missing = [key for key in required if not os.getenv(key, "").strip()]
    if missing:
        raise SystemExit("Set these variables in the root .env file: " + ", ".join(missing))
    cli.run_app(server)

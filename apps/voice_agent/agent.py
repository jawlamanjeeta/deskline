"""LiveKit worker for Deskline's browser voice playground."""

import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from livekit.agents import Agent, AgentServer, AgentSession, JobContext, JobProcess, cli, inference
from livekit.agents.voice import ConversationItemAddedEvent
from livekit.plugins import deepgram, elevenlabs, silero

from apps.voice_agent.llm_provider import LLMSettings

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

logger = logging.getLogger("deskline.voice")
server = AgentServer()

INSTRUCTIONS = (
    "You are Deskline, a friendly voice receptionist for a fictional barbershop. "
    "Speak in short, natural sentences in English. This is the voice playground. "
    "If asked to book, cancel, or reschedule, explain that appointment management "
    "is unavailable in this session. Never claim that a reservation was changed. "
    "Do not ask for personal contact details."
)


def prewarm(process: JobProcess) -> None:
    process.userdata["vad"] = silero.VAD.load()


server.setup_fnc = prewarm


@server.rtc_session(agent_name="deskline")
async def voice_session(ctx: JobContext) -> None:
    session = AgentSession(
        vad=ctx.proc.userdata["vad"],
        turn_handling={"turn_detection": inference.TurnDetector()},
        stt=deepgram.STT(model=os.getenv("DEEPGRAM_MODEL", "nova-3"), language="en"),
        llm=LLMSettings.from_env().create(),
        tts=elevenlabs.TTS(
            model=os.getenv("ELEVEN_MODEL", "eleven_flash_v2_5"),
            voice_id=os.getenv("ELEVEN_VOICE_ID", "21m00Tcm4TlvDq8ikWAM"),
        ),
    )

    @session.on("conversation_item_added")
    def log_turn(event: ConversationItemAddedEvent) -> None:
        latency = event.item.metrics.get("e2e_latency")
        if event.item.role == "assistant" and latency is not None:
            logger.info("voice_reply room=%s e2e_ms=%.0f", ctx.room.name, latency * 1000)

    await session.start(agent=Agent(instructions=INSTRUCTIONS), room=ctx.room)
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

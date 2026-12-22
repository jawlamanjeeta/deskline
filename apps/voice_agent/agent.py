"""LiveKit worker for Deskline's browser voice playground."""

import logging
import os
from pathlib import Path

import jwt
from dotenv import load_dotenv
from httpx2 import AsyncClient
from livekit import rtc
from livekit.agents import Agent, AgentServer, AgentSession, JobContext, JobProcess, cli, inference, llm
from livekit.agents.voice import (
    AgentStateChangedEvent, ConversationItemAddedEvent, FunctionToolsExecutedEvent, UserStateChangedEvent,
)
from livekit.plugins import deepgram, elevenlabs, silero

from apps.backend.voice_scope import HEADER, ROOM_PREFIX, verify_voice_scope
from apps.voice_agent.appointment_agent import AppointmentAgent, BookingApiError, WorkspaceAppointmentAgent, booking_request
from apps.voice_agent.conversation_history import ConversationHistory
from apps.voice_agent.llm_provider import LLMSettings
from apps.voice_agent.playground_events import PlaygroundEvents

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

logger = logging.getLogger("deskline.voice")
server = AgentServer(
    host=os.getenv("DESKLINE_VOICE_HEALTH_HOST", "127.0.0.1"),
    port=int(os.getenv("DESKLINE_VOICE_HEALTH_PORT", "8081")),
)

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
    room_name = ctx.job.room.name
    workspace_call = room_name.startswith(ROOM_PREFIX)
    events = None
    history = None
    headers = {"Authorization": f"Bearer {api_key}"}
    backend_url = os.getenv("DESKLINE_APPOINTMENT_API_URL", "http://127.0.0.1:8000")
    if workspace_call:
        try:
            if len(api_key.encode()) < 32:
                raise jwt.InvalidTokenError("Workspace service key is unavailable.")
            verify_voice_scope(ctx.job.metadata, api_key, room=room_name, require_transcript_consent=True)
        except jwt.InvalidTokenError:
            logger.warning("Rejected workspace voice session for room %s", room_name)
            ctx.shutdown(reason="Invalid workspace voice scope")
            return
        headers[HEADER] = ctx.job.metadata
        events = PlaygroundEvents(ctx.room, f"caller-{room_name.removeprefix(ROOM_PREFIX)}")
        ctx.add_shutdown_callback(events.close)

    try:
        await ctx.connect()
    except rtc.ConnectError:
        logger.warning("Could not join LiveKit room %s", room_name)
        ctx.shutdown(reason="LiveKit room connection failed")
        return

    def emit_tool(event: dict) -> None:
        if history:
            history.add_tool(event["name"], event["status"])
        if events:
            events.emit(event)

    if api_key:
        client = AsyncClient(
            base_url=backend_url,
            headers=headers,
            timeout=4,
        )
        ctx.add_shutdown_callback(client.aclose)
        try:
            business = await booking_request(client, "GET", "/api/business")
        except BookingApiError:
            logger.warning("Appointment API unavailable for room %s", room_name)
            if events:
                await events.publish({"kind": "error"})
                ctx.shutdown(reason="Workspace business unavailable")
                return
        else:
            agent_class = WorkspaceAppointmentAgent if workspace_call else AppointmentAgent
            agent = agent_class(client, business, emit=emit_tool if events else None)
    model = LLMSettings.from_env().create()
    session = AgentSession(
        vad=ctx.proc.userdata["vad"],
        turn_handling={
            "turn_detection": inference.TurnDetector(),
            # Give low-confidence turn endings more time while keeping the SDK's normal minimum delay.
            # Let the final STT segment arrive before committing resumed speech.
            "endpointing": {"min_delay": 1.0, "max_delay": 6.5},
            "preemptive_generation": {"enabled": not isinstance(agent, AppointmentAgent)},
        },
        stt=deepgram.STT(model=os.getenv("DEEPGRAM_MODEL", "nova-3"), language="en"),
        llm=model,
        tts=elevenlabs.TTS(
            model=os.getenv("ELEVEN_MODEL", "eleven_flash_v2_5"),
            voice_id=os.getenv("ELEVEN_VOICE_ID") or "hpp4J3VqNfWAUOO0d1Us",
        ),
    )

    async def close_model() -> None:
        try:
            await session.aclose()
        finally:
            await model.aclose()

    ctx.add_shutdown_callback(close_model)
    if workspace_call:
        history = ConversationHistory(room_name.removeprefix(ROOM_PREFIX), backend_url, headers)
        session.on("close", history.close)
        ctx.add_shutdown_callback(history.flush)

    speech_ended_at: float | None = None
    user_turn_committed = False

    @session.on("user_state_changed")
    def track_speech_boundary(event: UserStateChangedEvent) -> None:
        nonlocal speech_ended_at, user_turn_committed
        if event.new_state == "speaking":
            speech_ended_at = None
            user_turn_committed = False
        elif event.old_state == "speaking":
            speech_ended_at = event.speech_timestamp if event.speech_timestamp is not None else event.created_at

    @session.on("conversation_item_added")
    def track_user_turn(event: ConversationItemAddedEvent) -> None:
        nonlocal user_turn_committed
        if isinstance(event.item, llm.ChatMessage):
            if event.item.role == "user":
                user_turn_committed = True
            if history:
                history.add_message(event.item)

    @session.on("agent_state_changed")
    def log_reply_latency(event: AgentStateChangedEvent) -> None:
        nonlocal speech_ended_at, user_turn_committed
        if event.new_state != "speaking" or speech_ended_at is None or not user_turn_committed:
            return
        elapsed = event.created_at - speech_ended_at
        speech_ended_at = None
        user_turn_committed = False
        if elapsed >= 0:
            latency_ms = round(elapsed * 1000)
            logger.info("voice_reply room=%s e2e_ms=%d", room_name, latency_ms)
            if history:
                history.add_reply_latency(latency_ms)
            if events:
                events.emit({"kind": "latency", "ms": latency_ms})

    @session.on("function_tools_executed")
    def log_tools(event: FunctionToolsExecutedEvent) -> None:
        if events:
            for call, output in event.zipped():
                if output is not None:
                    emit_tool({"kind": "tool", "name": call.name,
                               "status": "failed" if output.is_error else "finished"})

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

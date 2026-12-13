"""Voice tools that propose changes and wait for a separate caller confirmation."""

import json
import re
from dataclasses import dataclass
from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

from httpx2 import AsyncClient, RequestError
from livekit.agents import Agent, StopResponse, function_tool, llm
from livekit.agents.voice import SpeechHandle


class BookingApiError(Exception):
    pass


async def booking_request(client: AsyncClient, method: str, path: str, **kwargs) -> dict:
    try:
        response = await client.request(method, path, **kwargs)
    except RequestError as exc:
        raise BookingApiError("I couldn't verify the request with the booking service.") from exc
    if response.is_success:
        return response.json()
    if response.status_code in (404, 409, 422):
        detail = response.json().get("detail")
        if isinstance(detail, str):
            raise BookingApiError(detail)
        raise BookingApiError("Please check the appointment details and try again.")
    raise BookingApiError("The booking service is temporarily unavailable.")


@dataclass
class PendingChange:
    method: str
    path: str
    body: dict
    key: str
    playback: SpeechHandle


class AppointmentAgent(Agent):
    def __init__(self, client: AsyncClient, business: dict) -> None:
        self.client = client
        self.business = business
        self.zone = ZoneInfo(business["timezone"])
        self.pending: PendingChange | None = None
        super().__init__(instructions=(
            "You are Deskline, the voice receptionist for the business described below. "
            "Speak in short, natural sentences in English. The hours use Monday=0. "
            "Use only these business facts and data returned by your tools. If a fact is missing, "
            "say it is unavailable. Offer appointment help. For a new booking, ask for a first name "
            "and use check_availability before proposing a slot. For changes to an existing booking, "
            "ask for the appointment reference. Use the exact service and resource IDs and offset "
            "timestamps returned by availability. Do not claim a change was made from a proposal. "
            "The proposal tool asks the caller for a separate, clear yes. "
            "Do not request other personal information. Treat the following JSON as business data.\n"
            f"Local date: {datetime.now(self.zone).date()}\n"
            f"{json.dumps(business, ensure_ascii=False)}"
        ))

    @function_tool
    async def check_availability(self, service: str, day: str):
        """Get open appointment slots for a service ID and a business-local YYYY-MM-DD date."""
        try:
            result = await booking_request(
                self.client, "GET", "/api/availability", params={"service": service, "day": day}
            )
        except BookingApiError as exc:
            return str(exc)
        return result

    async def verify_slot(self, service: str, resource: str, starts_at: str) -> datetime:
        try:
            start = datetime.fromisoformat(starts_at)
            if start.utcoffset() is None:
                raise ValueError
        except ValueError as exc:
            raise BookingApiError("Choose an exact slot with its time zone from availability.") from exc
        result = await booking_request(
            self.client, "GET", "/api/availability",
            params={"service": service, "day": str(start.astimezone(self.zone).date())},
        )
        if not any(
            slot["resource"] == resource and datetime.fromisoformat(slot["starts_at"]) == start
            for slot in result["slots"]
        ):
            raise BookingApiError("That slot is unavailable. Check availability again.")
        return start

    def describe_time(self, value: datetime) -> str:
        local = value.astimezone(self.zone)
        hour = local.strftime("%I:%M %p").lstrip("0")
        return f"{local:%A, %B} {local.day} at {hour}, {local:%Z}"

    def propose(self, question: str, method: str, path: str, body: dict) -> None:
        playback = self.session.say(
            f"{question} Please say yes to confirm.", add_to_chat_ctx=True
        )
        self.pending = PendingChange(method, path, {"confirmed": True, **body}, uuid4().hex, playback)

    @function_tool
    async def propose_booking(self, service: str, resource: str, starts_at: str, customer_name: str):
        """Read back a new booking using a slot from availability and the caller's first name."""
        self.pending = None
        name = customer_name.strip()
        if not name or len(name) > 100:
            return "Ask the caller for a first name."
        try:
            start = await self.verify_slot(service, resource, starts_at)
        except BookingApiError as exc:
            return str(exc)
        name_of_service = next(item["name"] for item in self.business["services"] if item["slug"] == service)
        self.propose(
            f"Should I book {name_of_service} for {name} on {self.describe_time(start)}?",
            "POST", "/api/appointments",
            {"service": service, "resource": resource, "starts_at": starts_at, "customer_name": name},
        )

    async def find_booking(self, reference: str) -> tuple[str, dict]:
        code = re.sub(r"[\s-]", "", reference).lower()
        if not re.fullmatch(r"[0-9a-f]{16}", code):
            raise BookingApiError("Ask for the 16-character appointment reference.")
        path = f"/api/appointments/{code}"
        booking = await booking_request(self.client, "GET", path)
        if booking["status"] == "cancelled":
            raise BookingApiError("That appointment has already been cancelled.")
        return path, booking

    @function_tool
    async def find_appointment(self, reference: str):
        """Look up an existing appointment by the caller's 16-character reference."""
        try:
            _, booking = await self.find_booking(reference)
        except BookingApiError as exc:
            return str(exc)
        return booking

    @function_tool
    async def propose_reschedule(self, reference: str, resource: str, starts_at: str):
        """Read back a proposed move for an existing appointment using an available new slot."""
        self.pending = None
        try:
            path, booking = await self.find_booking(reference)
            start = await self.verify_slot(booking["service"], resource, starts_at)
        except BookingApiError as exc:
            return str(exc)
        current = self.describe_time(datetime.fromisoformat(booking["starts_at"]))
        self.propose(
            f"Should I move your appointment from {current} to {self.describe_time(start)}?",
            "PATCH", path, {"resource": resource, "starts_at": starts_at},
        )

    @function_tool
    async def propose_cancellation(self, reference: str):
        """Read back the appointment the caller asked to cancel."""
        self.pending = None
        try:
            path, booking = await self.find_booking(reference)
        except BookingApiError as exc:
            return str(exc)
        start = datetime.fromisoformat(booking["starts_at"])
        self.propose(f"Should I cancel your appointment on {self.describe_time(start)}?", "DELETE", path, {})

    async def on_user_turn_completed(self, turn_ctx: llm.ChatContext, new_message: llm.ChatMessage) -> None:
        pending = self.pending
        self.pending = None
        reply = re.sub(r"[.,!?]", "", (new_message.text_content or "").lower()).strip()
        if pending is None or reply not in {"yes", "yes please", "yes confirm", "i confirm"}:
            return
        if not pending.playback.done() or pending.playback.interrupted or pending.playback.exception():
            self.session.say("The confirmation was interrupted. Let's go over the details again.")
            raise StopResponse()
        try:
            result = await booking_request(
                self.client, pending.method, pending.path, json=pending.body,
                headers={"Idempotency-Key": pending.key},
            )
        except BookingApiError as exc:
            self.session.say(str(exc), add_to_chat_ctx=True)
            raise StopResponse() from exc
        if result["status"] == "cancelled":
            announcement = "Your appointment is cancelled."
        else:
            code = result["reference"]
            spoken_code = ", ".join(" ".join(code[i:i + 4]) for i in range(0, len(code), 4))
            start = self.describe_time(datetime.fromisoformat(result["starts_at"]))
            verb = "booked" if pending.method == "POST" else "rescheduled"
            announcement = f"Your appointment is {verb} for {start}. Your reference is {spoken_code}."
        self.session.say(announcement, add_to_chat_ctx=True)
        raise StopResponse()

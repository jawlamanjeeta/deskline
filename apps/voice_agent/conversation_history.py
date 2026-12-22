"""Save a text-only snapshot of a workspace call when the session closes."""

import asyncio
import logging
from datetime import UTC, datetime

from httpx2 import AsyncClient, RequestError
from livekit.agents import llm
from livekit.agents.voice import CloseEvent

logger = logging.getLogger(__name__)
MAX_ENTRIES = 500
MAX_MESSAGE_LENGTH = 4096


class ConversationHistory:
    def __init__(self, call_id: str, base_url: str, headers: dict[str, str]) -> None:
        self.call_id = call_id
        self.base_url = base_url
        self.headers = headers
        self.started_at = datetime.now(UTC)
        self.messages: list[dict] = []
        self.tools: list[dict] = []
        self.reply_latencies_ms: list[int] = []
        self.transcript_truncated = False
        self.tool_log_truncated = False
        self.save_task: asyncio.Task[None] | None = None

    def add_message(self, item: llm.ChatMessage) -> None:
        if item.role not in ("user", "assistant") or not (content := (item.text_content or "").strip()):
            return
        if len(self.messages) >= MAX_ENTRIES:
            self.transcript_truncated = True
            return
        self.transcript_truncated |= len(content) > MAX_MESSAGE_LENGTH
        self.messages.append({
            "recorded_at": datetime.fromtimestamp(item.created_at, UTC).isoformat(),
            "role": item.role, "content": content[:MAX_MESSAGE_LENGTH], "interrupted": item.interrupted,
        })

    def add_tool(self, name: str, status: str) -> None:
        if len(self.tools) >= MAX_ENTRIES:
            self.tool_log_truncated = True
            return
        self.tools.append({"recorded_at": datetime.now(UTC).isoformat(), "name": name, "status": status})

    def close(self, event: CloseEvent) -> None:
        if self.save_task is None:
            status = {"error": "failed", "job_shutdown": "interrupted"}.get(event.reason.value, "completed")
            self.save_task = asyncio.create_task(self.save(status, datetime.fromtimestamp(event.created_at, UTC)))

    def add_reply_latency(self, milliseconds: int) -> None:
        if 0 <= milliseconds <= 3600000 and len(self.reply_latencies_ms) < MAX_ENTRIES:
            self.reply_latencies_ms.append(milliseconds)

    async def flush(self) -> None:
        if self.save_task is not None:
            await self.save_task
        else:
            await self.save("interrupted", datetime.now(UTC))

    async def save(self, status: str, ended_at: datetime) -> None:
        snapshot = {
            "started_at": self.started_at.isoformat(), "ended_at": max(ended_at, self.started_at).isoformat(),
            "status": status, "messages": sorted(self.messages, key=lambda entry: entry["recorded_at"]),
            "tools": self.tools, "transcript_truncated": self.transcript_truncated,
            "tool_log_truncated": self.tool_log_truncated,
            "reply_latencies_ms": self.reply_latencies_ms,
        }
        async with AsyncClient(base_url=self.base_url, headers=self.headers, timeout=3) as client:
            for attempt in range(3):
                try:
                    response = await client.put(f"/api/internal/conversations/{self.call_id}", json=snapshot)
                except RequestError:
                    pass
                else:
                    if response.is_success:
                        return
                    if response.status_code < 500 and response.status_code != 429:
                        break
                if attempt < 2:
                    await asyncio.sleep(.25 * 2**attempt)
        logger.warning("Could not save conversation %s", self.call_id)

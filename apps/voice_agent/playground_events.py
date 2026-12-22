"""Send call diagnostics to the workspace participant over LiveKit."""

import asyncio
import json
import logging

from livekit import rtc
from livekit.rtc.participant import PublishDataError

logger = logging.getLogger(__name__)
TOPIC = "deskline.playground"


class PlaygroundEvents:
    def __init__(self, room: rtc.Room, participant: str) -> None:
        self.room = room
        self.participant = participant
        self.pending: set[asyncio.Task[None]] = set()

    async def publish(self, event: dict) -> None:
        try:
            await self.room.local_participant.publish_data(
                json.dumps(event), destination_identities=[self.participant], topic=TOPIC,
            )
        except (PublishDataError, RuntimeError):
            logger.debug("Could not publish playground diagnostics", exc_info=True)

    def emit(self, event: dict) -> None:
        task = asyncio.create_task(self.publish(event))
        self.pending.add(task)
        task.add_done_callback(self.pending.discard)

    async def close(self) -> None:
        pending = tuple(self.pending)
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)

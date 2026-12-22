import asyncio
import json
from collections.abc import AsyncIterator

KEEPALIVE_SECONDS = 15


class EventHub:
    """Sends small "this changed" messages to every open browser."""

    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._queues: set[asyncio.Queue[str]] = set()

    def start(self) -> None:
        self._loop = asyncio.get_running_loop()

    def publish(self, event: str, **data: object) -> None:
        """Can be called from any thread."""
        message = f"event: {event}\ndata: {json.dumps(data)}\n\n"
        if self._loop and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._send, message)

    def _send(self, message: str) -> None:
        for queue in self._queues:
            queue.put_nowait(message)

    async def stream(self) -> AsyncIterator[str]:
        queue: asyncio.Queue[str] = asyncio.Queue()
        self._queues.add(queue)
        try:
            yield ": connected\n\n"
            while True:
                try:
                    yield await asyncio.wait_for(queue.get(), KEEPALIVE_SECONDS)
                except TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            self._queues.discard(queue)

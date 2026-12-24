"""Live messages to every open dashboard, over WebSocket."""

import asyncio
import hashlib
import hmac
import json
import time
from typing import Any

from fastapi import WebSocket
from pydantic import BaseModel


class Hub:
    def __init__(self) -> None:
        self._open: set[asyncio.Queue[str]] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    def attach(self) -> None:
        self._loop = asyncio.get_running_loop()

    def send(self, kind: str, data: Any) -> None:
        """Can be called from any thread."""
        if self._loop is None or self._loop.is_closed():
            return
        ready = data.model_dump(mode="json") if isinstance(data, BaseModel) else data
        message = json.dumps({"kind": kind, "data": ready})
        self._loop.call_soon_threadsafe(self._spread, message)

    def _spread(self, message: str) -> None:
        for queue in self._open:
            if queue.full():
                queue.get_nowait()  # A page that is too slow loses the oldest message.
            queue.put_nowait(message)

    async def serve(self, socket: WebSocket, first: list[tuple[str, BaseModel]]) -> None:
        queue: asyncio.Queue[str] = asyncio.Queue(500)
        self._open.add(queue)
        try:
            for kind, data in first:
                await socket.send_json({"kind": kind, "data": data.model_dump(mode="json")})
            closed = asyncio.create_task(_until_closed(socket))
            while True:
                message = asyncio.create_task(queue.get())
                await asyncio.wait({message, closed}, return_when=asyncio.FIRST_COMPLETED)
                if closed.done():
                    message.cancel()
                    return
                await socket.send_text(message.result())
        except (RuntimeError, OSError):
            return
        finally:
            self._open.discard(queue)


async def _until_closed(socket: WebSocket) -> None:
    while (await socket.receive())["type"] != "websocket.disconnect":
        pass


def ticket_is_valid(ticket: str, secret: str) -> bool:
    """A ticket is made by the website for a signed-in user: "<expiry>.<signature>"."""
    expiry, _, signature = ticket.partition(".")
    if not expiry.isdigit() or int(expiry) < time.time():
        return False
    good = hmac.new(secret.encode(), f"live:{expiry}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(good, signature)

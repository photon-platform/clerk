"""Multi-tab async SSE EventBus and external ``focus.json`` mtime watcher for ``clerkd``."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from ..focus import list_focus_slots

__all__ = [
    "EventBus",
    "watch_focus_file",
]


class EventBus:
    """In-process async fan-out bus pushing Server-Sent Events to all open tabs/windows."""

    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[tuple[str, dict[str, Any]]]] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """Bind the active ASGI event loop so sync worker threads can publish safely."""
        self._loop = loop

    @property
    def subscriber_count(self) -> int:
        """Return number of currently connected SSE clients."""
        return len(self._subscribers)

    def publish(self, event: str, payload: dict[str, Any]) -> None:
        """Broadcast ``(event, payload)`` safely from either async or sync worker threads."""
        if not self._subscribers:
            return
        if self._loop is not None and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._enqueue_all, event, payload)
        else:
            self._enqueue_all(event, payload)

    def _enqueue_all(self, event: str, payload: dict[str, Any]) -> None:
        for queue in list(self._subscribers):
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                queue.put_nowait((event, payload))
            except asyncio.QueueFull:
                pass

    async def subscribe(self) -> AsyncIterator[str]:
        """Yield SSE-formatted event frames until the client disconnects."""
        queue: asyncio.Queue[tuple[str, dict[str, Any]]] = asyncio.Queue(maxsize=64)
        self._subscribers.add(queue)
        try:
            yield "event: connected\ndata: {\"ok\": true}\n\n"
            while True:
                try:
                    event, payload = await asyncio.wait_for(queue.get(), timeout=20.0)
                    encoded = json.dumps(payload, separators=(",", ":"))
                    yield f"event: {event}\ndata: {encoded}\n\n"
                except TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            self._subscribers.discard(queue)


async def watch_focus_file(
    bus: EventBus,
    focus_path: Path,
    *,
    poll_interval: float = 1.0,
) -> None:
    """Poll ``focus.json`` mtime and push ``focus_updated`` SSE events on external writes.

    Detects focus updates originating from ``clerk mcp``, ``svxiv`` (``P``), or
    ``clerk focus set`` CLI invocations in separate processes.
    """
    last_mtime = focus_path.stat().st_mtime_ns if focus_path.is_file() else 0
    while True:
        await asyncio.sleep(poll_interval)
        try:
            cur_mtime = focus_path.stat().st_mtime_ns if focus_path.is_file() else 0
        except OSError:
            continue
        if cur_mtime != last_mtime and cur_mtime > 0:
            last_mtime = cur_mtime
            slots = list_focus_slots(focus_file=focus_path)
            bus.publish(
                "focus_updated",
                {"slots": {k: v.to_dict() for k, v in slots.items()}},
            )

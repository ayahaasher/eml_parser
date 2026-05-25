"""Per-job in-memory SSE event bus.

Each ingest job gets one bus. Workers `publish` events; SSE endpoint subscribes
and yields them. Buses self-clean once the job emits `done` and all subscribers
have drained their queues.

In-memory only — sufficient for single-process FastAPI. If we ever go
multi-process (gunicorn workers, separate task queue), swap to Redis pub/sub or
similar; the publish/subscribe API stays the same.
"""
from __future__ import annotations

import asyncio
import json
import logging
import threading
from collections import deque
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import AsyncIterator


log = logging.getLogger("events")

REPLAY_BUFFER = 200  # events kept for late subscribers


@dataclass
class Event:
    type: str
    ts: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    payload: dict = field(default_factory=dict)

    def to_sse(self) -> str:
        body = {"type": self.type, "ts": self.ts, **self.payload}
        return json.dumps(body, ensure_ascii=False)


class JobBus:
    def __init__(self, job_id: str) -> None:
        self.job_id = job_id
        self._subs: list[asyncio.Queue[Event | None]] = []
        self._loop: asyncio.AbstractEventLoop | None = None
        self._buffer: deque[Event] = deque(maxlen=REPLAY_BUFFER)
        self._lock = threading.Lock()
        self._closed = False

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    # ----- producer (sync, called from worker thread) -----
    def publish(self, type_: str, **payload) -> None:
        ev = Event(type=type_, payload=payload)
        with self._lock:
            self._buffer.append(ev)
            subs = list(self._subs)
        for q in subs:
            self._safe_put(q, ev)
        if type_ == "done":
            with self._lock:
                self._closed = True
            for q in subs:
                self._safe_put(q, None)  # sentinel: stream closed

    def _safe_put(self, q: asyncio.Queue[Event | None], item: Event | None) -> None:
        if self._loop is None:
            return
        try:
            self._loop.call_soon_threadsafe(q.put_nowait, item)
        except RuntimeError:
            log.debug("event loop closed, dropping event")

    # ----- consumer -----
    async def subscribe(self) -> AsyncIterator[Event]:
        q: asyncio.Queue[Event | None] = asyncio.Queue()
        with self._lock:
            # replay buffered events for late subscribers (browser reconnect, etc.)
            for e in list(self._buffer):
                q.put_nowait(e)
            self._subs.append(q)
            already_closed = self._closed
        if already_closed:
            q.put_nowait(None)

        try:
            while True:
                item = await q.get()
                if item is None:
                    break
                yield item
        finally:
            with self._lock:
                if q in self._subs:
                    self._subs.remove(q)


class _Registry:
    def __init__(self) -> None:
        self._buses: dict[str, JobBus] = {}
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None

    def attach_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        with self._lock:
            for b in self._buses.values():
                b.bind_loop(loop)

    def get_or_create(self, job_id: str) -> JobBus:
        with self._lock:
            bus = self._buses.get(job_id)
            if bus is None:
                bus = JobBus(job_id)
                if self._loop is not None:
                    bus.bind_loop(self._loop)
                self._buses[job_id] = bus
            return bus

    def get(self, job_id: str) -> JobBus | None:
        with self._lock:
            return self._buses.get(job_id)


registry = _Registry()


def asdict_event(e: Event) -> dict:
    return asdict(e)

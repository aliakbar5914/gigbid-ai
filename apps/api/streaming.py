"""SSE bridge to LangGraph streams (Part D): the run viewer never stares at a spinner.

POST /api/jobs/{id}/run starts the graph in a background task and returns the thread id at
once; the browser opens GET /api/runs/{thread}/events (EventSource) and receives one event per
finished node, then a final `done` event. Events are kept per thread so a client that connects
late (or refreshes) first gets the backlog, then live events."""
from __future__ import annotations

import asyncio
import json
from collections import defaultdict
from typing import AsyncIterator

_backlog: dict[str, list[dict]] = defaultdict(list)
_listeners: dict[str, set[asyncio.Queue]] = defaultdict(set)
_tasks: dict[str, asyncio.Task] = {}


async def publish(thread_id: str, event: dict) -> None:
    _backlog[thread_id].append(event)
    del _backlog[thread_id][:-200]  # keep the last 200 events
    for q in list(_listeners[thread_id]):
        q.put_nowait(event)


def emitter(thread_id: str):
    async def emit(event: dict) -> None:
        await publish(thread_id, event)
    return emit


def start(thread_id: str, coro) -> None:
    """Run a graph coroutine in the background; publish `done` (or `error`) when it ends."""
    if thread_id in _tasks and not _tasks[thread_id].done():
        return

    async def run():
        try:
            await coro
            await publish(thread_id, {"node": "__done__"})
        except Exception as e:  # surfaced in the UI; the thread stays checkpointed
            await publish(thread_id, {"node": "__error__", "info": {"error": type(e).__name__}})
    _backlog.pop(thread_id, None)
    _tasks[thread_id] = asyncio.create_task(run())


def running(thread_id: str) -> bool:
    return thread_id in _tasks and not _tasks[thread_id].done()


async def sse(thread_id: str) -> AsyncIterator[str]:
    q: asyncio.Queue = asyncio.Queue()
    _listeners[thread_id].add(q)
    try:
        for ev in list(_backlog[thread_id]):
            yield f"data: {json.dumps(ev, default=str)}\n\n"
        if not running(thread_id) and _backlog[thread_id]:
            return
        while True:
            try:
                ev = await asyncio.wait_for(q.get(), timeout=15)
            except asyncio.TimeoutError:
                yield ": keep-alive\n\n"  # stops proxies from closing an idle stream
                continue
            yield f"data: {json.dumps(ev, default=str)}\n\n"
            if ev["node"] in {"__done__", "__error__"}:
                return
    finally:
        _listeners[thread_id].discard(q)

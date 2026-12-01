"""Run / resume bid and conversation threads with a durable checkpointer (C6) and a live ToolHub.

Checkpointer + long-term store:
  * DATABASE_URL set (docker compose, deployment): Postgres (AsyncPostgresSaver +
    AsyncPostgresStore), as the assignment requires.
  * otherwise: SQLite files under data/processed (laptop, tests, CI).
Both are durable: kill the process while a proposal waits for approval, restart, approve, and
the thread resumes from its checkpoint (the submit is exactly-once via the idempotency key).
"""
from __future__ import annotations

import contextlib
import os
from typing import Any, AsyncIterator

from langgraph.types import Command

from agent.config import ROOT
from agent.graphs.bid_graph import build_bid_graph
from agent.graphs.conversation_graph import build_conversation_graph
from agent.mcp_client import ToolHub, set_hub
from agent.tracing import current_trace, new_trace_id, run_config

CKPT = os.getenv("GIGBID_CHECKPOINTS", str(ROOT / "data/processed/checkpoints.sqlite"))


@contextlib.asynccontextmanager
async def _checkpointer() -> AsyncIterator[Any]:
    url = os.getenv("DATABASE_URL")
    if url:
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
        async with AsyncPostgresSaver.from_conn_string(url) as saver:
            await saver.setup()
            yield saver
    else:
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
        async with AsyncSqliteSaver.from_conn_string(CKPT) as saver:
            yield saver


class Graphs:
    """Both compiled graphs sharing one checkpointer and one store."""

    def __init__(self, bid, conversation):
        self.bid, self.conversation = bid, conversation

    def for_thread(self, thread_id: str):
        return self.conversation if ":conv-" in thread_id or thread_id.startswith("conv-") \
            else self.bid


@contextlib.asynccontextmanager
async def session(transport: str | None = None, both: bool = False) -> AsyncIterator[Any]:
    """Yields the bid graph (default, used by the CLI and tests) or a `Graphs` pair."""
    from agent.memory.store import get_store
    async with _checkpointer() as saver, ToolHub(transport) as h:
        set_hub(h)
        store = get_store()
        try:
            bid = build_bid_graph(checkpointer=saver, store=store)
            yield Graphs(bid, build_conversation_graph(checkpointer=saver, store=store)) \
                if both else bid
        finally:
            set_hub(None)


def thread_cfg(thread_id: str, user_id: str | None = None) -> dict:
    return run_config(thread_id, user_id)


def _ensure_trace():
    if current_trace.get() is None:
        current_trace.set(new_trace_id())


async def stream_job(graph, job: dict, thread_id: str, user_id: str = "demo",
                     persona: str | None = None, mode: str = "updates"):
    """Yield (node, update) as each node finishes; stops at the approval interrupt."""
    _ensure_trace()
    start = {"job": job, "user_id": user_id, "status": "running"}
    if persona:
        start["persona"] = persona
    async for chunk in graph.astream(start, thread_cfg(thread_id, user_id), stream_mode=mode):
        for node, upd in chunk.items():
            yield node, upd


async def stream_conversation(graph, thread: dict, thread_id: str, user_id: str = "demo",
                              persona: str | None = None):
    _ensure_trace()
    start = {"thread": thread, "user_id": user_id, "status": "running"}
    if persona:
        start["persona"] = persona
    async for chunk in graph.astream(start, thread_cfg(thread_id, user_id),
                                     stream_mode="updates"):
        for node, upd in chunk.items():
            yield node, upd


async def resume(graph, thread_id: str, decision: dict, user_id: str | None = None):
    _ensure_trace()
    async for chunk in graph.astream(Command(resume=decision), thread_cfg(thread_id, user_id),
                                     stream_mode="updates"):
        for node, upd in chunk.items():
            yield node, upd


async def pending_approval(graph, thread_id: str) -> dict | None:
    snap = await graph.aget_state(thread_cfg(thread_id))
    for t in snap.tasks:
        for itr in t.interrupts:
            return itr.value
    return None


async def final_state(graph, thread_id: str) -> dict:
    return (await graph.aget_state(thread_cfg(thread_id))).values


async def history(graph, thread_id: str, limit: int = 100) -> list[dict]:
    """Checkpoint history (newest first): the run viewer lists it and can replay from any node."""
    out = []
    async for snap in graph.aget_state_history(thread_cfg(thread_id), limit=limit):
        out.append({"checkpoint_id": snap.config["configurable"].get("checkpoint_id"),
                    "next": list(snap.next), "step": (snap.metadata or {}).get("step"),
                    "status": snap.values.get("status"), "created_at": snap.created_at})
    return out


async def replay(graph, thread_id: str, checkpoint_id: str, user_id: str | None = None):
    """Re-run a thread from an earlier checkpoint (a fork: the old history is kept)."""
    _ensure_trace()
    cfg = thread_cfg(thread_id, user_id)
    cfg["configurable"]["checkpoint_id"] = checkpoint_id
    async for chunk in graph.astream(None, cfg, stream_mode="updates"):
        for node, upd in chunk.items():
            yield node, upd

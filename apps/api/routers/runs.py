"""Run viewer: full run detail, live SSE events, checkpoint history and replay."""
from __future__ import annotations

import os

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from agent.runner import final_state, history, pending_approval, replay
from apps.api import db, streaming
from apps.api.auth.security import current_user
from apps.api.deps import graphs, owned_thread
from apps.api.schemas.models import HistoryItem, RunDetail, RunOut, RunRow
from apps.api.services import index_from_state, node_summary

router = APIRouter(prefix="/api/runs", tags=["runs"])


def trace_url(trace_id: str | None) -> str | None:
    """Link to the full trace (LangSmith project filtered by our trace tag)."""
    base = os.getenv("LANGSMITH_TRACE_URL")  # e.g. https://smith.langchain.com/o/<org>/projects/p/<id>
    return f"{base}?searchModel=%7B%22tags%22%3A%5B%22trace%3A{trace_id}%22%5D%7D" \
        if base and trace_id else None


@router.get("", response_model=list[RunRow])
def list_runs(kind: str | None = None, user: dict = Depends(current_user)):
    return db.list_runs(user["id"], kind)


@router.get("/{thread_id}", response_model=RunDetail)
async def detail(thread_id: str = Depends(owned_thread), user: dict = Depends(current_user),
                 g=Depends(graphs)):
    graph = g.for_thread(thread_id)
    st = await final_state(graph, thread_id)
    row = next((r for r in db.list_runs(user["id"]) if r["thread_id"] == thread_id), {})
    return RunDetail(thread_id=thread_id, pending=await pending_approval(graph, thread_id),
                     trace_url=trace_url(row.get("trace_id")),
                     **{k: v for k, v in st.items() if k in RunDetail.model_fields
                        and k not in {"thread_id", "pending"}})


@router.get("/{thread_id}/summary", response_model=RunOut)
async def summary(thread_id: str = Depends(owned_thread), g=Depends(graphs)):
    graph = g.for_thread(thread_id)
    st = await final_state(graph, thread_id)
    return RunOut(thread_id=thread_id, status=st.get("status", "unknown"),
                  decision=st.get("decision"), route=st.get("route"),
                  draft=(st.get("draft") or {}).get("cover_letter"),
                  awaiting_approval=await pending_approval(graph, thread_id) is not None,
                  submission=st.get("submission"))


@router.get("/{thread_id}/events")
async def events(thread_id: str = Depends(owned_thread)):
    """Server-Sent Events: one `data:` line per finished node, then `__done__`."""
    return StreamingResponse(streaming.sse(thread_id), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/{thread_id}/history", response_model=list[HistoryItem])
async def run_history(thread_id: str = Depends(owned_thread), g=Depends(graphs)):
    rows = await history(g.for_thread(thread_id), thread_id)
    return [HistoryItem(**{**r, "created_at": str(r["created_at"]) if r["created_at"] else None})
            for r in rows]


@router.post("/{thread_id}/replay/{checkpoint_id}")
async def replay_from(checkpoint_id: str, thread_id: str = Depends(owned_thread),
                      user: dict = Depends(current_user), g=Depends(graphs)) -> dict:
    """Re-run from any earlier checkpoint (a fork; history is kept). Streams like a run."""
    graph = g.for_thread(thread_id)

    async def go():
        async for node, upd in replay(graph, thread_id, checkpoint_id, user["id"]):
            if node != "__interrupt__":
                await streaming.publish(thread_id, node_summary(node, upd))
        index_from_state(thread_id, user["id"], await final_state(graph, thread_id),
                         pending=await pending_approval(graph, thread_id) is not None)
    streaming.start(thread_id, go())
    return {"thread_id": thread_id, "events": f"/api/runs/{thread_id}/events"}

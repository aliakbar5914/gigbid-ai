"""Human approval (R4 / C5): resumes the interrupted LangGraph thread. A page refresh never
loses a pending approval because it lives in the checkpointer, not in the browser."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from agent.runner import pending_approval
from apps.api import streaming
from apps.api.auth.security import current_user
from apps.api.deps import graphs, owned_thread
from apps.api.schemas.models import ApprovalIn
from apps.api.services import decide

router = APIRouter(prefix="/api/approvals", tags=["approvals"])


@router.get("")
async def pending(user: dict = Depends(current_user), g=Depends(graphs)) -> list[dict]:
    from apps.api import db
    out = []
    for r in db.list_runs(user["id"]):
        if r["status"] == "awaiting_approval":
            p = await pending_approval(g.for_thread(r["thread_id"]), r["thread_id"])
            if p:
                out.append({"thread_id": r["thread_id"], "kind": p.get("kind"),
                            "title": r["title"]})
    return out


@router.get("/{thread_id}")
async def get_pending(thread_id: str = Depends(owned_thread), g=Depends(graphs)) -> dict:
    p = await pending_approval(g.for_thread(thread_id), thread_id)
    if not p:
        raise HTTPException(404, "no pending approval")
    return p


@router.post("/{thread_id}")
async def submit_decision(body: ApprovalIn, thread_id: str = Depends(owned_thread),
                          user: dict = Depends(current_user), g=Depends(graphs)) -> dict:
    graph = g.for_thread(thread_id)
    if not await pending_approval(graph, thread_id):
        raise HTTPException(409, "no pending approval for this thread")
    if body.action == "edit" and not body.text:
        raise HTTPException(422, "edit needs the edited text")
    if body.action == "reject" and not body.reason:
        raise HTTPException(422, "reject needs a reason")
    st = await decide(graph, user, thread_id, body.model_dump(exclude_none=True),
                      streaming.emitter(thread_id))
    return {"thread_id": thread_id, "status": st.get("status"),
            "awaiting_approval": await pending_approval(graph, thread_id) is not None,
            "submission": st.get("submission") or st.get("sent"),
            "compliance": st.get("compliance")}

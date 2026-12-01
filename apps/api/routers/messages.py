"""Client threads: suggested replies + interview slots, approved before sending."""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends

from agent.mcp_client import hub
from agent.runner import final_state, pending_approval
from apps.api import db
from apps.api.auth.security import current_user
from apps.api.deps import graphs
from apps.api.services import conv_thread, start_conversation

router = APIRouter(prefix="/api/messages", tags=["messages"])
FINISHED = {"sent", "rejected", "blocked"}


@router.get("")
async def threads(user: dict = Depends(current_user)) -> list[dict]:
    res = await hub().call("client_liaison", "list_messages", {})
    runs = db.list_runs(user["id"], "conversation")
    out = []
    for t in res["threads"]:
        if t.get("persona") and t["persona"] != user["persona"] \
                and not user["persona"].startswith("user_"):
            continue  # demo threads seeded for another persona
        mine = [r for r in runs if r["thread_id"].startswith(conv_thread(user["id"],
                                                                          t["thread_id"]))]
        latest = mine[0] if mine else None
        out.append({**t, "gigbid_thread": latest["thread_id"] if latest else None,
                    "status": latest["status"] if latest else None})
    return out


@router.post("/{thread_id}/draft")
async def draft_reply(thread_id: str, user: dict = Depends(current_user),
                      g=Depends(graphs)) -> dict:
    """Run the conversation graph to its approval interrupt (intent, reply, slots). A thread
    whose last reply was already sent or rejected gets a fresh run; old checkpoints are kept."""
    tid = conv_thread(user["id"], thread_id)
    if await pending_approval(g.conversation, tid):
        return {"thread_id": tid}
    if (await final_state(g.conversation, tid)).get("status") in FINISHED:
        tid = f"{tid}-{int(time.time())}"
    return {"thread_id": await start_conversation(g.conversation, user, thread_id, tid)}

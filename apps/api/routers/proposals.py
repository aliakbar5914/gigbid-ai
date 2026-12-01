"""Proposal studio helpers and the pipeline board."""
from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException

from agent.guards import compliance_scan
from agent.handoffs import Paragraph
from agent.llm import structured
from agent.runner import final_state, pending_approval
from apps.api import db
from apps.api.auth.security import current_user
from apps.api.deps import graphs, owned_thread
from apps.api.schemas.models import RegenerateIn
from apps.api.services import sync_pipeline

router = APIRouter(prefix="/api", tags=["proposals"])
LANES = ["drafted", "submitted", "viewed", "replied", "interview", "hired", "lost"]
LANE_OF = {"awaiting_approval": "drafted", "submitted": "submitted", "replied": "replied",
           "interview": "interview", "hired": "hired", "lost": "lost", "viewed": "viewed"}


@router.post("/proposals/{thread_id}/regenerate")
async def regenerate_paragraph(body: RegenerateIn, thread_id: str = Depends(owned_thread),
                               g=Depends(graphs)) -> dict:
    """Rewrite ONE paragraph of the pending draft using only the same evidence. The result is
    returned to the editor; it only reaches the marketplace through approve-with-edit, which
    re-runs Compliance first."""
    graph = g.bid
    if not await pending_approval(graph, thread_id):
        raise HTTPException(409, "no pending draft")
    st = await final_state(graph, thread_id)
    paras = [p for p in re.split(r"\n\s*\n", st["draft"]["cover_letter"]) if p.strip()]
    if len(paras) == 1:  # single block: treat sentences in groups of ~3 as paragraphs
        sents = re.split(r"(?<=[.!?])\s+", paras[0])
        paras = [" ".join(sents[i:i + 3]) for i in range(0, len(sents), 3)]
    if body.paragraph >= len(paras):
        raise HTTPException(422, f"draft has {len(paras)} paragraphs")
    ev = {k: {"title": v["title"], "snippet": v.get("snippet", "")[:300]}
          for k, v in (st.get("evidence") or {}).items()}
    out, _ = await structured("writer", "regenerate_paragraph",
                              {"paragraph": paras[body.paragraph], "evidence": ev,
                               "instruction": body.instruction or "make it more specific"},
                              Paragraph, ctx={"paragraph": paras[body.paragraph]})
    paras[body.paragraph] = out.text
    text = "\n\n".join(paras)
    return {"text": text, "paragraphs": paras, "precheck": compliance_scan(text)}


@router.get("/pipeline")
def pipeline(user: dict = Depends(current_user)) -> dict:
    board: dict[str, list] = {lane: [] for lane in LANES}
    for r in db.list_runs(user["id"], "job"):
        lane = LANE_OF.get(r["status"] or "")
        if lane:
            board[lane].append(r)
    return {"lanes": LANES, "board": board}


@router.post("/pipeline/sync")
async def pipeline_sync(user: dict = Depends(current_user)) -> dict:
    """Pull marketplace events now (the worker also does this on a schedule)."""
    return await sync_pipeline(user)

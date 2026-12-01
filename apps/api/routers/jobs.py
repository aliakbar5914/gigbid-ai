"""Job inbox and job runs."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from agent.mcp_client import hub
from apps.api import db, streaming
from apps.api.auth.security import current_user
from apps.api.deps import graphs
from apps.api.schemas.models import JobCard, RunRow
from apps.api.services import analyze_job, job_thread

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.get("", response_model=list[JobCard])
async def inbox(q: str = "", user: dict = Depends(current_user)):
    """New jobs ranked by fit (analysed ones first), with risk, action, price and Connects.
    With autonomy=auto_skip_low_fit, jobs the graph skipped are hidden (never auto-sent)."""
    runs = {r["job_id"]: r for r in db.list_runs(user["id"], "job")}
    try:
        res = await hub().call("scout", "search_jobs", {"query": q, "limit": 50})
        jobs = res["jobs"]
    except Exception:  # marketplace down: show what we already know (the UI shows a banner)
        jobs = [{"job_id": r["job_id"], "title": r["title"], "category": r["category"],
                 "connects_cost": r["connects"]} for r in runs.values()]
    auto_skip = user["settings"].get("autonomy") == "auto_skip_low_fit"
    cards = []
    for j in jobs:
        run = runs.get(j["job_id"])
        if auto_skip and run and run["status"] == "skipped":
            continue
        cards.append(JobCard(**j, run=RunRow(**run) if run else None))
    cards.sort(key=lambda c: (c.run is None, -(c.run.fit or 0) if c.run else 0))
    return cards


@router.post("/{job_id}/run")
async def run_job(job_id: str, user: dict = Depends(current_user), g=Depends(graphs)) -> dict:
    """Starts the bid graph in the background; follow it at /api/runs/{thread}/events."""
    if not job_id.replace("-", "").replace("_", "").isalnum():
        raise HTTPException(422, "bad job id")
    tid = job_thread(user["id"], job_id)
    streaming.start(tid, analyze_job(g.bid, user, job_id, streaming.emitter(tid)))
    return {"thread_id": tid, "events": f"/api/runs/{tid}/events"}

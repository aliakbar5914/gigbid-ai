"""Operations shared by the API and the background worker, so both behave identically.

Thread ids are scoped by user ("<user_id>:job-<job_id>", "<user_id>:conv-<thread>"), which keeps
every user's checkpoints apart (tenant scoping) and makes re-running the same job idempotent.
"""
from __future__ import annotations

import time
from typing import Awaitable, Callable

from agent.llm import usage_totals
from agent.marketplace_port import MarketplaceUnavailable
from agent.mcp_client import hub
from agent.memory.promotion_rules import record_outcome
from agent.runner import final_state, pending_approval, resume, stream_conversation, stream_job
from agent.tracing import current_trace, new_trace_id
from apps.api import db

Emit = Callable[[dict], Awaitable[None]] | None
OUTCOME_STATUSES = {"replied", "interview", "hired", "lost"}


def job_thread(user_id: str, job_id: str) -> str:
    return f"{user_id}:job-{job_id}"


def conv_thread(user_id: str, thread_id: str) -> str:
    return f"{user_id}:conv-{thread_id}"


def owns(user: dict, thread_id: str) -> bool:
    return thread_id.startswith(f"{user['id']}:")


def node_summary(node: str, upd: dict | None) -> dict:
    """Small, PII-free summary of one node's update for the live run viewer."""
    tr = ((upd or {}).get("trace") or [{}])[-1]
    info = {k: v for k, v in tr.items() if k not in {"node", "ts"}}
    return {"node": node, "info": info, "status": (upd or {}).get("status"), "ts": time.time()}


def index_from_state(thread_id: str, user_id: str, st: dict, secs: float | None = None,
                     pending: bool = False) -> None:
    job, price = st.get("job") or {}, st.get("price") or {}
    tot = usage_totals(st.get("usage") or {})
    status = "awaiting_approval" if pending else st.get("status")
    db.upsert_run(thread_id, user_id, kind="job", job_id=job.get("job_id"),
                  title=job.get("title"), status=status, category=job.get("category"),
                  fit=(st.get("fit") or {}).get("score"), risk=(st.get("risk") or {}).get("score"),
                  action=(st.get("decision") or {}).get("action"),
                  price=f"{price['type']} ${price['amount']:g}" if price else None,
                  connects=price.get("connects_cost") or job.get("connects_cost"),
                  flags=(st.get("risk") or {}).get("flags", []), trace_id=current_trace.get(),
                  latency_s=round(secs, 2) if secs is not None else None,
                  tokens=int(tot["in"] + tot["out"]), cost_usd=round(tot["cost"], 6))


async def analyze_job(graph, user: dict, job_id: str, emit: Emit = None) -> str:
    """Run the bid graph for one job up to the approval interrupt (or a terminal state)."""
    current_trace.set(current_trace.get() or new_trace_id())
    tid = job_thread(user["id"], job_id)
    if (await final_state(graph, tid)).get("status"):
        return tid  # already analysed: idempotent (a worker restart never re-analyses)
    t0 = time.perf_counter()
    try:
        job = await hub().call("scout", "get_job", {"job_id": job_id})
    except MarketplaceUnavailable:
        db.upsert_run(tid, user["id"], kind="job", job_id=job_id, status="degraded_queued",
                      title=f"(queued) {job_id}")
        if emit:
            await emit({"node": "scout", "status": "degraded_queued",
                        "info": {"error": "marketplace unavailable, job queued"}})
        return tid
    db.upsert_run(tid, user["id"], kind="job", job_id=job_id, title=job["title"],
                  status="running", category=job.get("category"))
    async for node, upd in stream_job(graph, job, tid, user["id"], user["persona"]):
        if emit and node != "__interrupt__":
            await emit(node_summary(node, upd))
    st = await final_state(graph, tid)
    index_from_state(tid, user["id"], st, time.perf_counter() - t0,
                     pending=await pending_approval(graph, tid) is not None)
    return tid


async def decide(graph, user: dict, thread_id: str, decision: dict, emit: Emit = None) -> dict:
    """Resume an interrupted thread with the human's approve / edit / reject."""
    current_trace.set(current_trace.get() or new_trace_id())
    async for node, upd in resume(graph, thread_id, decision, user["id"]):
        if emit and node != "__interrupt__":
            await emit(node_summary(node, upd))
    st = await final_state(graph, thread_id)
    pending = await pending_approval(graph, thread_id) is not None
    if decision.get("action") == "reject":
        db.q("insert into rejections (user_id, thread_id, reason, created) values (?,?,?,?)",
             (user["id"], thread_id, decision.get("reason", ""), time.time()))
    if ":conv-" in thread_id:
        db.upsert_run(thread_id, user["id"], status="awaiting_approval" if pending
                      else st.get("status"))
    else:
        index_from_state(thread_id, user["id"], st, pending=pending)
    return st


async def start_conversation(graph, user: dict, thread_id: str, tid: str | None = None) -> str:
    current_trace.set(current_trace.get() or new_trace_id())
    tid = tid or conv_thread(user["id"], thread_id)
    res = await hub().call("client_liaison", "list_messages", {"thread_id": thread_id})
    thread = next(t for t in res["threads"] if t["thread_id"] == thread_id)
    async for _ in stream_conversation(graph, {"thread_id": thread_id}, tid, user["id"],
                                       user["persona"]):
        pass
    st = await final_state(graph, tid)
    db.upsert_run(tid, user["id"], kind="conversation", job_id=thread.get("job_id"),
                  title=f"Thread {thread_id}",
                  status="awaiting_approval" if await pending_approval(graph, tid)
                  else st.get("status"), category=(st.get("reply") or {}).get("intent"))
    return tid


async def sync_pipeline(user: dict) -> dict:
    """Pull proposal outcomes from the marketplace, move pipeline cards, and feed outcomes to
    long-term memory through the explicit promotion rule (never raw tool output)."""
    res = await hub().call("pipeline", "list_proposals", {})
    runs = {r["job_id"]: r for r in db.list_runs(user["id"], "job")}
    moved, promoted = 0, 0
    for p in res.get("proposals", []):
        run = runs.get(p["job_id"])
        if not run or p["status"] == run["status"]:
            continue
        db.upsert_run(run["thread_id"], user["id"], status=p["status"])
        moved += 1
        if p["status"] in OUTCOME_STATUSES:
            promoted += record_outcome(user["id"], run.get("category") or "other", p["id"],
                                       p["status"])
    return {"moved": moved, "outcome_categories_promoted": promoted}


async def retry_degraded(graph, user: dict) -> list[str]:
    """Jobs queued while the marketplace was down: try them again (worker, every 10 min)."""
    done = []
    for r in db.list_runs(user["id"], "job"):
        if r["status"] == "degraded_queued":
            db.q("delete from runs where thread_id=? and user_id=?", (r["thread_id"], user["id"]))
            tid = job_thread(user["id"], r["job_id"])
            st = await final_state(graph, tid)
            if st.get("status") == "degraded_queued":  # halted mid-run: start a fresh thread
                tid_retry = f"{tid}:retry-{int(time.time())}"
                job = await hub().call("scout", "get_job", {"job_id": r["job_id"]})
                async for _ in stream_job(graph, job, tid_retry, user["id"], user["persona"]):
                    pass
                index_from_state(tid_retry, user["id"], await final_state(graph, tid_retry),
                                 pending=await pending_approval(graph, tid_retry) is not None)
                done.append(tid_retry)
            else:
                done.append(await analyze_job(graph, user, r["job_id"]))
    return done


async def marketplace_ok() -> bool:
    try:
        await hub().call("pipeline", "get_connects_balance", {})
        return True
    except Exception:
        return False

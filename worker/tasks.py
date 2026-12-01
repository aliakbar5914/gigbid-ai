"""Background worker (E1): scouting and long agent runs on Arq/Redis, outside web requests.

    arq worker.tasks.WorkerSettings

Schedules (justified in docs/RUNBOOK.md):
* scout          : each user's saved searches; GigSim hourly, live Upwork every
                   marketplace.live_poll_minutes (240 = every 4 h, read-only, never scraping).
* retry_degraded : every 10 min, re-runs jobs queued while the marketplace was down.
* sync_pipeline  : every 30 min, pulls proposal outcomes -> pipeline board + outcome memory.
Idempotent: analyze_job's Arq job id is "analyze:<user>:<job>" (de-duplicated by Arq) and the
graph thread id is derived from user + job, so a worker restart resumes the same checkpointed
thread instead of analysing (or submitting) twice. The worker never approves or submits.
"""
from __future__ import annotations

import os

from arq import cron
from arq.connections import RedisSettings

from agent.config import cfg

DEFAULT_SEARCHES = ["react", "django", "shopify app", "stripe", "rag", "llm", "dbt", "dashboard"]


def _users():
    from apps.api import db
    from apps.api.auth.security import get_user
    return [get_user(r["id"]) for r in db.q("select id from users")]


async def startup(ctx):
    from agent.runner import session
    from agent.tracing import install_log_masking
    install_log_masking()
    ctx["session"] = session(both=True)
    ctx["graphs"] = await ctx["session"].__aenter__()


async def shutdown(ctx):
    await ctx["session"].__aexit__(None, None, None)


async def analyze_job(ctx, user_id: str, job_id: str) -> str:
    from apps.api.auth.security import get_user
    from apps.api.services import analyze_job as run
    return await run(ctx["graphs"].bid, get_user(user_id), job_id)


async def scout(ctx) -> dict:
    from agent.mcp_client import hub
    queued: dict[str, list[str]] = {}
    for user in _users():
        for q in user["settings"].get("saved_searches") or DEFAULT_SEARCHES:
            res = await hub().call("scout", "search_jobs", {"query": q, "limit": 20})
            for j in res["jobs"]:
                await ctx["redis"].enqueue_job("analyze_job", user["id"], j["job_id"],
                                               _job_id=f"analyze:{user['id']}:{j['job_id']}")
                queued.setdefault(user["id"], []).append(j["job_id"])
    return queued


async def retry_degraded(ctx) -> dict:
    from apps.api.services import marketplace_ok, retry_degraded as retry
    if not await marketplace_ok():
        return {"skipped": "marketplace still unavailable"}
    return {u["id"]: await retry(ctx["graphs"].bid, u) for u in _users()}


async def sync_pipeline(ctx) -> dict:
    from apps.api.services import sync_pipeline as sync
    return {u["id"]: await sync(u) for u in _users()}


def _scout_hours():
    if (os.getenv("MARKETPLACE_MODE") or cfg("marketplace", "mode")) == "gigsim":
        return None  # every hour
    step = max(1, cfg("marketplace", "live_poll_minutes") // 60)
    return set(range(0, 24, step))


class WorkerSettings:
    functions = [analyze_job, scout, retry_degraded, sync_pipeline]
    cron_jobs = [
        cron(scout, minute={0}, hour=_scout_hours()),
        cron(retry_degraded, minute=set(range(5, 60, 10))),
        cron(sync_pipeline, minute={15, 45}),
    ]
    on_startup, on_shutdown = startup, shutdown
    redis_settings = RedisSettings.from_dsn(os.getenv("REDIS_URL", "redis://localhost:6379/0"))
    max_jobs = 2  # stays well under the marketplace rate limit

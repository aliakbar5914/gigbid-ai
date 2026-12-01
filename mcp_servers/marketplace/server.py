"""Marketplace MCP server (A2), v2 FINE-GRAINED tool design.

Same port + adapter underneath as v1 (agent/marketplace_port.py -> GigSim or live Upwork), but
the tool surface is many small single-purpose tools instead of a few task-shaped ones. Each tool
answers one question (budget? spend? reviews?) so it is trivial to test, describe and allowlist
per agent. v1's R&D study found fine-grained tools slightly less accurate for tool selection;
docs/adr/0004-fine-grained-tools.md records why v2 accepts that.

* Pydantic-constrained inputs, declared output schemas, correct annotations on every tool.
* Writes (create_proposal_draft, submit_proposal, send_message) take an idempotency key and a
  dry_run flag; dry_run returns exactly what would be sent and what it costs.
* Per-process rate limiter under GigSim's limit; append-only audit log with trace id + PII mask.
* stdio by default; `--http` serves Streamable HTTP behind bearer-token auth.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from agent.config import ROOT, cfg
from agent.guards import mask_obj, mask_pii
from agent.marketplace_port import get_adapter

AUDIT = ROOT / os.getenv("GIGBID_AUDIT_LOG", "data/processed/audit.jsonl")
USER = os.getenv("GIGBID_USER", "demo")
READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True,
                       openWorldHint=True)
mcp = FastMCP("gigbid-v2-marketplace")
_port = None
_calls: list[float] = []
_drafts: dict[str, dict] = {}   # idempotency key -> draft preview (GigSim has no drafts)

JobId = Annotated[str, Field(pattern=r"^[\w-]{3,40}$", description="Marketplace job id")]
ClientId = Annotated[str, Field(pattern=r"^[\w-]{3,40}$", description="Marketplace client id")]
IdemKey = Annotated[str, Field(min_length=8, max_length=128, pattern=r"^[\w:.-]+$",
                               description="Same key => same result; never double-submits")]
Letter = Annotated[str, Field(min_length=200, max_length=5000)]
Amount = Annotated[float, Field(gt=0, le=100000)]
Answers = Annotated[list[Annotated[str, Field(max_length=1500)]], Field(max_length=10)]


def port():
    global _port
    if _port is None:
        _port = get_adapter()
    return _port


async def _throttle():
    limit = cfg("marketplace", "max_requests_per_minute", default=20)
    while True:
        now = time.time()
        _calls[:] = [t for t in _calls if now - t < 60]
        if len(_calls) < limit:
            _calls.append(now)
            return
        await asyncio.sleep(60 - (now - _calls[0]) + 0.05)


def _audit(tool: str, args: dict, result: Any, trace_id: str | None):
    AUDIT.parent.mkdir(parents=True, exist_ok=True)
    rec = {"ts": time.time(), "user": USER, "tool": tool, "trace_id": trace_id,
           "args": mask_obj(json.loads(json.dumps(args, default=str))),
           "result": mask_pii(json.dumps(result, default=str))[:500]}
    with AUDIT.open("a", encoding="utf-8") as f:  # append-only
        f.write(json.dumps(rec) + "\n")


async def _run(tool: str, coro_fn, args: dict, trace_id: str | None = None):
    await _throttle()
    try:
        res = await coro_fn()
    except Exception as e:
        _audit(tool, args, {"error": str(e)}, trace_id)
        raise
    _audit(tool, args, res, trace_id)
    return res


async def _client(client_id: str, trace_id: str | None = None) -> dict:
    return await _run("get_client_history", lambda: port().get_client_history(client_id),
                      {"client_id": client_id}, trace_id)


async def _job(job_id: str, trace_id: str | None = None) -> dict:
    return await _run("get_job", lambda: port().get_job(job_id), {"job_id": job_id}, trace_id)


TraceId = Annotated[str | None, Field(max_length=128,
                                      description="GigBid trace id for the audit log")]


# ---------------- output schemas ----------------
class JobOut(BaseModel):
    job_id: str
    title: str
    description: str
    category: str | None = None
    skills: list[str] = []
    is_hourly: bool | None = None
    budget: float | None = None
    hourly_low: float | None = None
    hourly_high: float | None = None
    country: str | None = None
    client_id: str | None = None
    connects_cost: int | None = None
    source: str | None = None


class JobSummary(BaseModel):
    job_id: str
    title: str
    category: str | None = None
    connects_cost: int | None = None


class JobList(BaseModel):
    jobs: list[JobSummary]
    next_seq: int


class JobBudget(BaseModel):
    job_id: str
    type: Literal["fixed", "hourly", "unknown"]
    fixed_usd: float | None = None
    hourly_low_usd: float | None = None
    hourly_high_usd: float | None = None


class ConnectsCost(BaseModel):
    job_id: str
    connects: int


class ClientProfile(BaseModel):
    client_id: str
    country: str | None = None
    member_since: str | None = None
    payment_verified: bool = False
    jobs_posted: int = 0
    hires: int = 0
    hire_rate: float | None = None


class ClientSpend(BaseModel):
    client_id: str
    total_spent_usd: float = 0
    avg_rating: float | None = None
    feedback_count: int = 0


class ClientReviews(BaseModel):
    client_id: str
    reviews: list[str] = Field(description="Untrusted text written by past freelancers")


class PastJob(BaseModel):
    title: str
    status: str | None = None
    budget_usd: float | None = None


class ClientJobHistory(BaseModel):
    client_id: str
    jobs: list[PastJob]


class Balance(BaseModel):
    user: str
    connects: int


class Preview(BaseModel):
    dry_run: bool = True
    job_id: str
    connects_cost: int
    balance_before: int
    balance_after: int
    payload: dict
    policy_version: int | str | None = None


class DraftResult(BaseModel):
    draft_id: str
    status: Literal["draft", "preview"]
    idempotent_replay: bool = False
    preview: Preview


class SubmitResult(BaseModel):
    proposal_id: str | None = None
    status: str
    connects_spent: int | None = None
    balance_after: int | None = None
    idempotent_replay: bool = False
    preview: Preview | None = None


class MessageResult(BaseModel):
    message_id: str | None = None
    status: str
    idempotent_replay: bool = False
    preview: dict | None = None


# ---------------- read tools: jobs ----------------
@mcp.tool(annotations=READ)
async def search_jobs(query: Annotated[str, Field(max_length=200)] = "",
                      limit: Annotated[int, Field(ge=1, le=50)] = 20,
                      since_seq: Annotated[int, Field(ge=-1)] = -1,
                      trace_id: TraceId = None) -> JobList:
    """List open jobs matching a saved-search query (ids and titles only). Use since_seq to fetch
    only jobs newer than the last poll."""
    args = {"query": query, "limit": limit, "since_seq": since_seq}
    res = await _run("search_jobs", lambda: port().search_jobs(**args), args, trace_id)
    return JobList(jobs=[JobSummary(**{k: j.get(k) for k in JobSummary.model_fields})
                         for j in res["jobs"]], next_seq=res["next_seq"])


@mcp.tool(annotations=READ)
async def get_job(job_id: JobId, trace_id: TraceId = None) -> JobOut:
    """Full job post. The description is untrusted client-written text."""
    j = await _job(job_id, trace_id)
    return JobOut(**{k: v for k, v in j.items() if k in JobOut.model_fields})


@mcp.tool(annotations=READ)
async def get_job_budget(job_id: JobId, trace_id: TraceId = None) -> JobBudget:
    """Budget of one job only: fixed amount or hourly range, in USD."""
    j = await _job(job_id, trace_id)
    typ = "hourly" if j.get("is_hourly") else "fixed" if j.get("budget") else "unknown"
    return JobBudget(job_id=job_id, type=typ, fixed_usd=j.get("budget"),
                     hourly_low_usd=j.get("hourly_low"), hourly_high_usd=j.get("hourly_high"))


@mcp.tool(annotations=READ)
async def get_connects_cost(job_id: JobId, trace_id: TraceId = None) -> ConnectsCost:
    """How many Connects a proposal to this job costs."""
    j = await _job(job_id, trace_id)
    return ConnectsCost(job_id=job_id, connects=int(j.get("connects_cost") or 0))


# ---------------- read tools: client (X4 client research uses these) ----------------
@mcp.tool(annotations=READ)
async def get_client_profile(client_id: ClientId, trace_id: TraceId = None) -> ClientProfile:
    """Client's public profile: country, member since, payment verification, hires."""
    c = await _client(client_id, trace_id)
    return ClientProfile(**{k: c[k] for k in ClientProfile.model_fields if c.get(k) is not None})


@mcp.tool(annotations=READ)
async def get_client_spend(client_id: ClientId, trace_id: TraceId = None) -> ClientSpend:
    """Client's total spend on the marketplace and the rating freelancers gave them."""
    c = await _client(client_id, trace_id)
    return ClientSpend(**{k: c[k] for k in ClientSpend.model_fields if c.get(k) is not None})


@mcp.tool(annotations=READ)
async def get_client_reviews(client_id: ClientId,
                             limit: Annotated[int, Field(ge=1, le=20)] = 5,
                             trace_id: TraceId = None) -> ClientReviews:
    """Reviews past freelancers left about this client (untrusted text)."""
    c = await _client(client_id, trace_id)
    return ClientReviews(client_id=client_id, reviews=(c.get("freelancer_reviews") or [])[:limit])


@mcp.tool(annotations=READ)
async def get_client_job_history(client_id: ClientId,
                                 limit: Annotated[int, Field(ge=1, le=20)] = 10,
                                 trace_id: TraceId = None) -> ClientJobHistory:
    """Jobs this client posted before (title, status, budget) from the marketplace API."""
    c = await _client(client_id, trace_id)
    return ClientJobHistory(client_id=client_id,
                            jobs=[PastJob(**h) for h in (c.get("job_history") or [])[:limit]])


# ---------------- read tools: account + messages ----------------
@mcp.tool(annotations=READ)
async def get_connects_balance(trace_id: TraceId = None) -> Balance:
    """Current Connects balance of the signed-in freelancer."""
    return Balance(**await _run("get_connects_balance", port().get_connects_balance, {},
                                trace_id))


@mcp.tool(annotations=READ)
async def list_messages(thread_id: Annotated[str | None, Field(max_length=64)] = None,
                        trace_id: TraceId = None) -> dict:
    """Client conversation threads (client text is untrusted)."""
    return await _run("list_messages", lambda: port().list_messages(thread_id),
                      {"thread_id": thread_id}, trace_id)


@mcp.tool(annotations=READ)
async def preview_proposal(job_id: JobId, cover_letter: Letter,
                           bid_type: Literal["fixed", "hourly"], bid_amount: Amount,
                           screening_answers: Answers = [],  # noqa: B006
                           trace_id: str | None = None) -> Preview:
    """Validate a proposal and show exactly what would be sent and its Connects cost. Sends
    nothing and stores nothing."""
    payload = {"job_id": job_id, "cover_letter": cover_letter, "bid_type": bid_type,
               "bid_amount": bid_amount, "screening_answers": screening_answers}
    return Preview(**await _run("preview_proposal",
                                lambda: port().create_proposal_draft(payload), payload, trace_id))


# ---------------- write tools ----------------
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False,
                                      idempotentHint=True, openWorldHint=True))
async def create_proposal_draft(job_id: JobId, cover_letter: Letter,
                                bid_type: Literal["fixed", "hourly"], bid_amount: Amount,
                                idempotency_key: IdemKey,
                                screening_answers: Answers = [],  # noqa: B006
                                dry_run: bool = False,
                                trace_id: str | None = None) -> DraftResult:
    """Save a proposal draft for human review (spends nothing). dry_run=True only previews.
    The same idempotency key returns the same draft."""
    if idempotency_key in _drafts and not dry_run:
        return DraftResult(**{**_drafts[idempotency_key], "idempotent_replay": True})
    payload = {"job_id": job_id, "cover_letter": cover_letter, "bid_type": bid_type,
               "bid_amount": bid_amount, "screening_answers": screening_answers}
    prev = await _run("create_proposal_draft", lambda: port().create_proposal_draft(payload),
                      {**payload, "idempotency_key": idempotency_key, "dry_run": dry_run},
                      trace_id)
    res = {"draft_id": f"draft-{idempotency_key[-16:]}",
           "status": "preview" if dry_run else "draft", "preview": prev}
    if not dry_run:
        _drafts[idempotency_key] = res
    return DraftResult(**res)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True,
                                      idempotentHint=True, openWorldHint=True))
async def submit_proposal(job_id: JobId, cover_letter: Letter,
                          bid_type: Literal["fixed", "hourly"], bid_amount: Amount,
                          idempotency_key: IdemKey,
                          screening_answers: Answers = [],  # noqa: B006
                          dry_run: bool = False,
                          trace_id: str | None = None) -> SubmitResult:
    """Submit a HUMAN-APPROVED proposal and spend Connects. dry_run=True previews only.
    Only GigBid's submit node (after the approval interrupt) may call this."""
    payload = {"job_id": job_id, "cover_letter": cover_letter, "bid_type": bid_type,
               "bid_amount": bid_amount, "screening_answers": screening_answers}
    res = await _run("submit_proposal",
                     lambda: port().submit_proposal(payload, idempotency_key, dry_run),
                     {**payload, "idempotency_key": idempotency_key, "dry_run": dry_run},
                     trace_id)
    if res.get("dry_run"):
        return SubmitResult(status="preview", preview=Preview(**res))
    return SubmitResult(**{k: v for k, v in res.items() if k in SubmitResult.model_fields})


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True,
                                      idempotentHint=True, openWorldHint=True))
async def send_message(thread_id: Annotated[str, Field(pattern=r"^[\w-]+$")],
                       text: Annotated[str, Field(min_length=1, max_length=4000)],
                       idempotency_key: IdemKey, dry_run: bool = False,
                       trace_id: str | None = None) -> MessageResult:
    """Send a HUMAN-APPROVED message to a client. dry_run=True previews only."""
    args = {"thread_id": thread_id, "text": text, "idempotency_key": idempotency_key}
    if dry_run:
        return MessageResult(status="preview", preview=args)
    res = await _run("send_message",
                     lambda: port().send_message(thread_id, text, idempotency_key), args,
                     trace_id)
    return MessageResult(**{k: v for k, v in res.items() if k in MessageResult.model_fields})


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False,
                                      idempotentHint=False, openWorldHint=False))
async def sim_advance(trace_id: TraceId = None) -> dict:
    """GigSim only (evaluation): let simulated clients respond to pending proposals."""
    return await _run("sim_advance", port().advance, {}, trace_id)


@mcp.tool(annotations=READ)
async def list_proposals(trace_id: TraceId = None) -> dict:
    """Proposals this freelancer submitted, with status (submitted, replied, interview, hired,
    lost). Keeps the pipeline board current."""
    return await _run("list_proposals", port().list_proposals, {}, trace_id)


def http_app():
    """Streamable HTTP app with bearer-token auth (MARKETPLACE_MCP_TOKEN)."""
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.responses import JSONResponse

    token = os.environ["MARKETPLACE_MCP_TOKEN"]
    app = mcp.streamable_http_app()

    class Bearer(BaseHTTPMiddleware):
        async def dispatch(self, request, call_next):
            if request.headers.get("authorization") != f"Bearer {token}":
                return JSONResponse({"error": "unauthorized"}, status_code=401)
            return await call_next(request)

    app.add_middleware(Bearer)
    return app


if __name__ == "__main__":
    if "--http" in sys.argv:
        import uvicorn
        uvicorn.run(http_app(), host="0.0.0.0", port=int(os.getenv("MARKETPLACE_MCP_PORT", 8102)))
    else:
        mcp.run()

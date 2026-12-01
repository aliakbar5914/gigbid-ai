"""GigBid FastAPI backend.

    uvicorn apps.api.main:app --reload --port 8000

* /api/* : the typed JSON API (OpenAPI at /openapi.json; the web client is generated from it).
* /      : the built web app (apps/web/dist) when present, so one URL serves everything.
Every request gets a trace id (X-Trace-Id header in and out) that follows the request through
the graph, every MCP tool call and the audit log (agent/tracing.py)."""
from __future__ import annotations

import contextlib
import logging
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from agent.config import ROOT, profile_name
from agent.llm import backend
from agent.runner import session
from agent.tracing import current_trace, install_log_masking, new_trace_id, setup_langsmith
from apps.api import db
from apps.api.routers import analytics, approvals, auth, jobs, messages, proposals, runs
from apps.api.schemas.models import Health
from apps.api.services import marketplace_ok


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    install_log_masking()
    setup_langsmith()
    db.connect()
    async with session(both=True) as graphs:
        app.state.graphs = graphs
        yield


app = FastAPI(title="GigBid API", version="1.0.0", lifespan=lifespan)


@app.middleware("http")
async def trace_middleware(request: Request, call_next):
    tid = request.headers.get("x-trace-id") or new_trace_id()
    token = current_trace.set(tid[:64])
    try:
        response = await call_next(request)
    finally:
        current_trace.reset(token)
    response.headers["X-Trace-Id"] = tid[:64]
    return response


@app.get("/api/health", response_model=Health, tags=["health"])
async def health():
    """The UI polls this; marketplace=unavailable shows the degraded-mode banner."""
    queued = db.one("select count(*) as n from runs where status='degraded_queued'") or {}
    return Health(marketplace="ok" if await marketplace_ok() else "unavailable",
                  queued_jobs=queued.get("n", 0), llm_backend=backend(), profile=profile_name())


for r in (auth, jobs, runs, approvals, proposals, messages, analytics):
    app.include_router(r.router)

# ---------------- web app (single-URL deployment) ----------------
DIST = Path(os.getenv("GIGBID_WEB_DIST", ROOT / "apps/web/dist"))
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        """Client-side routes (/inbox, /studio/...) all serve index.html."""
        f = DIST / path
        return FileResponse(f if path and f.is_file() else DIST / "index.html")
else:
    logging.getLogger(__name__).info("web dist not found at %s; API only", DIST)

"""Observability (E3) and PII-safe logging (E4).

* One trace id per user request. The API creates it (or takes the X-Trace-Id header), the runner
  puts it in a context variable and in the LangGraph run metadata, the ToolHub adds it to every
  marketplace MCP call, and the marketplace server writes it to the append-only audit log. So
  the same id links the UI request, the graph run, every tool call and the audit record.
* LangSmith tracing turns on when LANGSMITH_TRACING=true and LANGSMITH_API_KEY are set in .env.
  Inputs and outputs are PII-masked before they leave the process.
* `install_log_masking()` masks emails, phone numbers, card numbers and IBANs in every log line.
"""
from __future__ import annotations

import contextvars
import logging
import os
import uuid

from agent.guards import mask_obj, mask_pii

current_trace: contextvars.ContextVar[str | None] = contextvars.ContextVar("trace", default=None)


def new_trace_id() -> str:
    return uuid.uuid4().hex[:16]


def trace_id() -> str | None:
    return current_trace.get()


def run_config(thread_id: str, user_id: str | None = None) -> dict:
    """LangGraph config: thread id for the checkpointer, trace id + tags for LangSmith."""
    tid = current_trace.get()
    return {"configurable": {"thread_id": thread_id}, "recursion_limit": 60,
            "run_name": f"gigbid:{thread_id}",
            "metadata": {"trace_id": tid, "thread_id": thread_id, "user_id": user_id},
            "tags": ["gigbid", f"trace:{tid}"] if tid else ["gigbid"]}


class _MaskFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = mask_pii(str(record.msg))
        if record.args:
            record.args = tuple(mask_pii(str(a)) for a in record.args) \
                if isinstance(record.args, tuple) else record.args
        return True


def install_log_masking() -> None:
    root = logging.getLogger()
    if not any(isinstance(f, _MaskFilter) for f in root.filters):
        root.addFilter(_MaskFilter())
    for h in root.handlers:
        if not any(isinstance(f, _MaskFilter) for f in h.filters):
            h.addFilter(_MaskFilter())


def langsmith_enabled() -> bool:
    return os.getenv("LANGSMITH_TRACING", "false").lower() == "true" and bool(
        os.getenv("LANGSMITH_API_KEY"))


def setup_langsmith() -> None:
    """Mask PII in everything LangSmith records (langsmith reads these hooks from the client)."""
    if not langsmith_enabled():
        return
    try:
        from langsmith.run_trees import get_cached_client

        # The LangChain tracer reuses this cached client, so masking applies to every run.
        get_cached_client(hide_inputs=mask_obj, hide_outputs=mask_obj)
    except Exception as e:  # tracing must never break the app
        logging.getLogger(__name__).warning("LangSmith setup failed: %s", e)

"""Helpers shared by the bid-graph nodes."""
from __future__ import annotations

import time

from agent.config import cfg


def persona_of(state: dict) -> str:
    """The signed-in user's persona for this thread (default: config `persona`)."""
    return state.get("persona") or cfg("persona")


def trace(node: str, **info) -> list[dict]:
    return [{"node": node, "ts": time.time(), **info}]


def job_fields(job: dict) -> dict:
    return {k: job.get(k) for k in ("job_id", "title", "skills", "is_hourly", "budget",
                                    "hourly_low", "hourly_high", "country", "connects_cost",
                                    "category", "duration", "experience_level")}


def evidence_text(evidence: dict[str, dict]) -> str:
    return "\n".join(f"[{e['id']}] ({e['type']}) {e['title']}: {e.get('snippet', '')[:350]}"
                     for e in evidence.values())


def over_budget(state: dict) -> bool:
    toks = sum(u.get("in", 0) + u.get("out", 0) for u in (state.get("usage") or {}).values())
    return (state.get("steps", 0) >= cfg("budgets", "max_graph_steps")
            or toks >= cfg("budgets", "max_tokens_per_job"))

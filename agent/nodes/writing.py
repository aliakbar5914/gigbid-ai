"""Writer, claim verifier (B3) and critic. The supervisor decides when each runs; revision
counters (`draft_rev`, `verified_rev`, `critiqued_rev`) tell it what is stale."""
from __future__ import annotations

import json
import os

from agent.config import cfg
from agent.guards import wrap_untrusted
from agent.handoffs import Critique, ProposalDraft
from agent.llm import structured
from agent.memory.store import outcome_notes, style_rules
from agent.nodes.common import evidence_text, persona_of, trace
from rag.ingest.loaders import load_profile
from rag.verify import apply_fixes, verify


async def writer(state: dict) -> dict:
    job, ev = state["job"], state.get("evidence", {})
    crit = state.get("critiques") or []
    feedback = crit[-1]["issues"] if crit and crit[-1].get("send_back") else []
    user = state.get("user_id", "demo")
    style = ""
    if rules := style_rules(user):
        style += "User style rules (must follow):\n- " + "\n- ".join(rules)
    if notes := outcome_notes(user, job.get("category", "other")):
        style += f"\nPast outcomes in this category: {notes}"
    rev = state.get("draft_rev", 0) + 1
    missing = (state.get("fit") or {}).get("missing", [])
    draft, usage = await structured(
        "writer", os.getenv("GIGBID_WRITER_PROMPT", cfg("prompts", "writer", default="writer")),
        {"freelancer": load_profile(persona_of(state)).get("title", "a freelancer"),
         "job_spec": state["job_spec"], "price": state["price"],
         "client_brief": state.get("client_brief") or {}, "evidence": evidence_text(ev),
         "missing": missing, "feedback": feedback, "style_rules": style,
         "job_post": wrap_untrusted(job["description"])},
        ProposalDraft, ctx={"job_spec": state["job_spec"], "evidence": ev,
                            "client_brief": state.get("client_brief"),
                            "revision": state.get("revisions", 0)})
    draft = draft.model_copy(update={"job_id": job["job_id"], "revision": rev})
    return {"draft": draft.model_dump(), "draft_rev": rev, "usage": usage, "steps": 1,
            "trace": trace("writer", draft_rev=rev, claims=len(draft.claims),
                           addressed_feedback=len(feedback))}


async def verifier(state: dict) -> dict:
    draft = ProposalDraft(**state["draft"])
    ver, usage = await verify(draft, state.get("evidence", {}))
    fixed = apply_fixes(draft, ver)
    return {"draft": fixed.model_dump(), "verification": ver.model_dump(),
            "unsupported_before": ver.unsupported, "verified_rev": state["draft_rev"],
            "usage": usage, "steps": 1,
            "trace": trace("verifier", claims=len(ver.checks), unsupported=ver.unsupported)}


async def critic(state: dict) -> dict:
    draft = state["draft"]
    crit, usage = await structured(
        "critic", "critic",
        {"job_spec": state["job_spec"], "verification": state.get("verification"),
         "draft": draft["cover_letter"] + "\n\nScreening answers: "
                  + json.dumps(draft.get("screening_answers", []))},
        Critique, ctx={"draft": draft["cover_letter"]})
    used = state.get("revisions", 0)
    send_back = not crit.approve and used < cfg("budgets", "max_revisions")
    return {"critiques": [{**crit.model_dump(), "send_back": send_back}],
            "revisions": used + 1 if send_back else used,
            "critiqued_rev": state["draft_rev"], "usage": usage, "steps": 1,
            "trace": trace("critic", approve=crit.approve, issues=crit.issues,
                           send_back=send_back)}

"""The three parallel analysts (R3): Job Analyst, Risk Assessor, Fit Matcher.
They run in the same superstep (fan-out with Send) and write distinct state keys."""
from __future__ import annotations

from agent.guards import detect_injection, scam_signals, wrap_untrusted
from agent.handoffs import FitReport, JobSpec, RiskReport
from agent.llm import structured
from agent.mcp_client import hub
from agent.nodes.common import evidence_text, job_fields, persona_of, trace
from rag.ingest.loaders import load_items, load_profile
from rag.variants.common import heuristic_requirements


async def analyst(state: dict) -> dict:
    """Untrusted text -> typed JobSpec. Has no tools at all."""
    job = state["job"]
    spec, usage = await structured("analyst", "analyst",
                                   {"fields": job_fields(job),
                                    "job_post": wrap_untrusted(job["description"])},
                                   JobSpec, ctx={"job": job})
    spec = spec.model_copy(update={"job_id": job["job_id"], "title": job["title"],
                                   "category": job.get("category", spec.category)})
    return {"job_spec": spec.model_dump(), "usage": usage, "steps": 1,
            "trace": trace("analyst", requirements=len(spec.requirements))}


async def risk_assessor(state: dict) -> dict:
    job = state["job"]
    client: dict = {}
    if job.get("client_id"):  # two small tools instead of one coarse "client history"
        cid = {"client_id": job["client_id"]}
        client = {**await hub().call("risk_assessor", "get_client_profile", cid),
                  **await hub().call("risk_assessor", "get_client_spend", cid)}
    text = f"{job['title']}\n{job['description']}"
    signals = {"scam_patterns": scam_signals(text), "injection": bool(detect_injection(text))}
    rep, usage = await structured("risk_assessor", "risk_assessor",
                                  {"signals": signals, "client": client,
                                   "job_post": wrap_untrusted(text)},
                                  RiskReport, ctx={"job": job, "client": client})
    if signals["injection"] and not rep.injection_detected:  # deterministic floor
        rep = rep.model_copy(update={"injection_detected": True,
                                     "flags": rep.flags + ["prompt_injection"]})
    return {"risk": rep.model_dump(), "client": client, "usage": usage, "steps": 1,
            "trace": trace("risk_assessor", score=rep.score, flags=rep.flags,
                           tools=["get_client_profile", "get_client_spend"])}


async def fit_matcher(state: dict) -> dict:
    """One `grade_requirement` call per requirement (V8 corrective loop + HyDE re-query on the
    portfolio server), then the LLM turns coverage into a FitReport. Runs before the Analyst has
    finished, so requirements come from the zero-LLM splitter."""
    job, persona = state["job"], persona_of(state)
    reqs = heuristic_requirements(job)
    coverage, evidence = {}, {}
    for r in reqs:
        g = await hub().call("fit_matcher", "grade_requirement",
                             {"requirement": r[:2000], "job_title": job["title"][:300], "k": 3,
                              "persona": persona})
        coverage[r] = {"evidence_ids": g["evidence_ids"], "strength": g["strength"],
                       "requeried": g["requeried"]}
        for it in g["items"]:
            evidence[it["id"]] = {**it, "claimable": True}
    if evidence:  # social proof: a review is kept only if it is about claimable work
        refs = {i["id"]: i.get("project") for i in load_items(persona) if i["type"] == "review"}
        revs = await hub().call("fit_matcher", "search_reviews",
                                {"query": f"{job['title']}. {' '.join(reqs)}"[:2000], "k": 2,
                                 "persona": persona})
        for it in revs["items"]:
            if refs.get(it["id"]) in evidence:
                evidence[it["id"]] = {**it, "claimable": True}
    fit, usage = await structured(
        "fit_matcher", "fit_matcher",
        {"profile": {k: v for k, v in load_profile(persona).items() if k != "synthetic"},
         "requirements": reqs, "coverage": coverage, "evidence": evidence_text(evidence)},
        FitReport, ctx={"coverage": coverage, "evidence": evidence, "job": job,
                        "profile": load_profile(persona)})
    for m in fit.matches:  # never let invented ids through
        m.evidence_ids = [e for e in m.evidence_ids if e in evidence]
    return {"fit": fit.model_dump(), "evidence": evidence, "usage": usage, "steps": 1,
            "trace": trace("fit_matcher", score=fit.score, evidence=list(evidence),
                           missing=len(fit.missing),
                           requeried=sum(c["requeried"] for c in coverage.values()))}

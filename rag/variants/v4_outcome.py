"""V4 outcome-aware ranking (ranking group).

Past proposals carry an outcome (won / replied / ignored) and the evidence ids they cited.
Evidence that helped win similar jobs before is boosted; evidence cited only in ignored
proposals is slightly demoted. "Similar" = the past job title shares content words with the
current job, so a win on a Shopify job does not boost evidence for a data-pipeline job.

    final score = hybrid RRF score + weight * outcome_prior(item)

Weights live in config (retrieval.outcome_weights). With no past proposals this is exactly V2."""
from __future__ import annotations

from agent.config import cfg
from rag.index.indexes import Index, content_terms
from rag.ingest.loaders import load_proposals
from rag.variants.common import heuristic_requirements, hybrid_ranking, to_items

DEFAULT_WEIGHTS = {"won": 1.0, "replied": 0.5, "ignored": -0.25, "scale": 0.01}


def outcome_prior(job: dict, persona: str) -> dict[str, float]:
    """item id -> prior in roughly [-1, 1], from past proposals on similar jobs."""
    w = {**DEFAULT_WEIGHTS, **(cfg("retrieval", "outcome_weights") or {})}
    job_terms = content_terms(f"{job.get('title', '')} {' '.join(job.get('skills') or [])}")
    prior: dict[str, float] = {}
    for p in load_proposals(persona):
        overlap = len(job_terms & content_terms(p.get("job_title", "")))
        if not overlap:
            continue
        sim = min(overlap / 3, 1.0)
        for ev in p.get("evidence_refs", []):
            prior[ev] = prior.get(ev, 0.0) + sim * w.get(p.get("outcome"), 0.0)
    return {k: max(-1.0, min(1.0, v)) for k, v in prior.items()}


def retrieve(job: dict, index: Index, k: int = 5, requirements: list[str] | None = None):
    title = job.get("title", "")
    queries = [f"{title}: {r}" for r in (requirements or heuristic_requirements(job))]
    scale = (cfg("retrieval", "outcome_weights") or {}).get("scale", DEFAULT_WEIGHTS["scale"])
    prior = outcome_prior(job, index.persona)
    boosted = [(cid, s + scale * prior.get(index.chunks[cid]["item_id"], 0.0))
               for cid, s in hybrid_ranking(index, queries)]
    return to_items(index, sorted(boosted, key=lambda x: -x[1]), k)

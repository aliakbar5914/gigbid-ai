"""V8 corrective / self-RAG loop as a LangGraph subgraph (agentic group, required), with an
optional V7 HyDE re-query (v2's shipped design).

    START -> retrieve -> grade --(weak requirements and attempts < max_requery)--> requery
                           ^                                                        |
                           └────────────────────────────────────────────────────────┘
                         grade --(otherwise)--> END

* retrieve : one hybrid (BM25 + dense, RRF) query per requirement.
* grade    : every candidate chunk is graded against the requirement with a deterministic grader
             (cosine similarity of the query to the chunk AND lexical support: content terms of
             the requirement found in the chunk). strong / partial / none, thresholds in config.
* requery  : requirements graded `none` are re-queried once, either with an expanded query
             (`mode="expand"`) or with a HyDE hypothetical proposal paragraph for that single
             requirement (`mode="hyde"`, its `key_terms` widen the lexical check).
* refuse   : requirements still `none` come back with no evidence ids; the Writer is told it
             may not claim them (the Fit Matcher lists them as `missing`).
"""
from __future__ import annotations

import functools
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from agent.config import cfg
from rag.index.indexes import Index, content_terms
from rag.variants.common import heuristic_requirements, hybrid_ranking, to_items

RANK = {"strong": 2, "partial": 1, "none": 0}


class CState(TypedDict, total=False):
    job: dict
    reqs: list[str]
    coverage: dict[str, dict]
    attempts: int
    weak: list[str]


def grade_chunks(index: Index, req: str, query: str, extra_terms: set[str] | None = None,
                 pool: int = 8, grade_query: str | None = None) -> dict[str, Any]:
    """Retrieve candidates with `query`, grade them against `grade_query` (default: `query`).
    HyDE re-queries pass the hypothetical as `query` but keep grading against the requirement,
    so an eloquent hypothetical can find new evidence but cannot make weak evidence look
    strong."""
    strong_t, partial_t = cfg("retrieval", "grade_strong"), cfg("retrieval", "grade_partial")
    min_ov = cfg("retrieval", "min_overlap", default=1)
    terms = content_terms(req) | (extra_terms or set())
    sims = index.similarities(grade_query or query)
    graded = []
    for cid, _ in hybrid_ranking(index, [query])[:pool]:
        s, ov = float(sims[cid]), len(terms & index.terms[cid])
        g = ("strong" if s >= strong_t and ov >= min_ov + 1 else
             "partial" if s >= partial_t and ov >= min_ov else "none")
        graded.append((cid, s, ov, g))
    graded.sort(key=lambda x: (-RANK[x[3]], -x[1]))
    best = graded[0] if graded else (None, 0.0, 0, "none")
    ids: list[str] = []
    for cid, _s, _ov, g in graded:
        iid = index.chunks[cid]["item_id"]
        if g != "none" and iid not in ids:
            ids.append(iid)
    return {"strength": best[3], "best": round(best[1], 4), "evidence_ids": ids[:3],
            "chunks": [(c, s, g) for c, s, _o, g in graded]}


def build(index: Index, mode: Literal["expand", "hyde"] = "hyde"):
    def retrieve(s: CState) -> dict:
        title = s["job"].get("title", "")
        return {"coverage": {r: grade_chunks(index, r, f"{title}: {r}") for r in s["reqs"]},
                "attempts": 0}

    def grade(s: CState) -> dict:
        return {"weak": [r for r, c in s["coverage"].items() if c["strength"] == "none"]}

    def requery(s: CState) -> dict:
        from rag.variants.v7_hyde import _hypothetical_obj
        cov, job = dict(s["coverage"]), s["job"]
        for r in s["weak"]:
            if mode == "hyde":
                h = _hypothetical_obj(job.get("title", ""), (r,), r)
                again = grade_chunks(index, r, h.text, extra_terms={
                    t for kt in h.key_terms for t in content_terms(kt)},
                    grade_query=f"{job.get('title', '')}: {r}")
            else:
                skills = " ".join(job.get("skills") or [])
                again = grade_chunks(index, r, f"{r} {skills} {job.get('title', '')}")
            again["requeried"] = True
            if RANK[again["strength"]] > RANK[cov[r]["strength"]] or (
                    again["strength"] == cov[r]["strength"] and again["best"] > cov[r]["best"]):
                cov[r] = again
            else:
                cov[r] = {**cov[r], "requeried": True}
        return {"coverage": cov, "attempts": s["attempts"] + 1}

    def route(s: CState) -> str:
        return ("requery" if s["weak"] and s["attempts"] < cfg("retrieval", "max_requery",
                                                                default=1) else END)

    g = StateGraph(CState)
    g.add_node("retrieve", retrieve)
    g.add_node("grade", grade)
    g.add_node("requery", requery)
    g.add_edge(START, "retrieve")
    g.add_edge("retrieve", "grade")
    g.add_conditional_edges("grade", route, ["requery", END])
    g.add_edge("requery", "grade")
    return g.compile()


@functools.lru_cache(maxsize=4)
def _graph(persona: str, mode: str):
    from rag.index.indexes import get_index
    return build(get_index(persona), mode)  # type: ignore[arg-type]


def retrieve_with_coverage(job: dict, index: Index, k: int = 5,
                           requirements: list[str] | None = None,
                           mode: str = "hyde") -> dict[str, Any]:
    reqs = requirements or heuristic_requirements(job)
    out = _graph(index.persona, mode).invoke({"job": job, "reqs": reqs})
    scored: dict[int, float] = {}
    for c in out["coverage"].values():
        for cid, s, g in c["chunks"]:
            scored[cid] = max(scored.get(cid, -1.0), RANK[g] + s)  # graded evidence first
    items = to_items(index, sorted(scored.items(), key=lambda x: -x[1]), k)
    coverage = {r: {"evidence_ids": c["evidence_ids"], "strength": c["strength"],
                    "best": c["best"], "requeried": bool(c.get("requeried"))}
                for r, c in out["coverage"].items()}
    return {"items": items, "coverage": coverage}


def retrieve(job: dict, index: Index, k: int = 5, requirements: list[str] | None = None,
             mode: str = "hyde"):
    return retrieve_with_coverage(job, index, k, requirements, mode)["items"]

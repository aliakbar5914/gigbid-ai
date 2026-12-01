"""V7 HyDE (query group): ask the LLM to write the *ideal proposal paragraph* a freelancer would
send for this job, then retrieve with that hypothetical text instead of the client's post.
Vague posts ("need a dev for my shop") become concrete, portfolio-shaped queries.

The hypothetical is produced by agent.llm (node `hyde`, prompt agent/prompts/hyde.md). Under the
fake backend it is a deterministic template (agent/fake_llm.py::_hyde), so the eval is free and
repeatable; the hypothetical is never shown to a client and never used as a claim."""
from __future__ import annotations

import functools

from agent.handoffs import HypotheticalProposal
from agent.llm import structured_sync
from rag.index.indexes import Index
from rag.variants.common import heuristic_requirements, hybrid_ranking, to_items


@functools.lru_cache(maxsize=512)
def _hypothetical_obj(title: str, reqs: tuple[str, ...], focus: str) -> HypotheticalProposal:
    res, _ = structured_sync("hyde", "hyde",
                             {"job_title": title, "requirements": list(reqs), "focus": focus},
                             HypotheticalProposal,
                             ctx={"job_title": title, "requirements": list(reqs),
                                  "focus": focus})
    return res


def hypothetical(job: dict, requirements: list[str] | None = None, focus: str = "") -> str:
    reqs = tuple(requirements or heuristic_requirements(job))
    return _hypothetical_obj(job.get("title", ""), reqs, focus).text


def retrieve(job: dict, index: Index, k: int = 5, requirements: list[str] | None = None):
    return to_items(index, hybrid_ranking(index, [hypothetical(job, requirements)]), k)

"""Variant factory: the deployed variant is chosen by config (retrieval.variant), and the config
value is set from evals/results/rag_eval.json (R6), not by default."""
from __future__ import annotations

import functools
import importlib

from agent.config import cfg
from rag.index.indexes import get_index

VARIANTS: dict[str, tuple[str, dict]] = {
    "v0_naive": ("rag.variants.v0_naive", {}),                          # baseline (required)
    "v1_decompose": ("rag.variants.v1_decompose", {}),                  # query group
    "v2_hybrid_whole": ("rag.variants.v2_hybrid", {"decompose": False}),  # ablation
    "v2_hybrid": ("rag.variants.v2_hybrid", {}),                        # retrieval group
    "v3_rerank": ("rag.variants.v3_rerank", {}),                        # retrieval group
    "v4_outcome": ("rag.variants.v4_outcome", {}),                      # ranking group
    "v7_hyde": ("rag.variants.v7_hyde", {}),                            # query group
    "v8_corrective": ("rag.variants.v8_corrective", {"mode": "expand"}),  # agentic, no HyDE
    "v8_corrective_hyde": ("rag.variants.v8_corrective", {"mode": "hyde"}),  # v2 design
}


def get_retriever(variant: str | None = None):
    mod, kwargs = VARIANTS[variant or cfg("retrieval", "variant")]
    return functools.partial(importlib.import_module(mod).retrieve, **kwargs)


def search(job: dict, requirements: list[str] | None = None, persona: str | None = None,
           k: int | None = None, variant: str | None = None) -> list[dict]:
    return get_retriever(variant)(job, get_index(persona), k=k or cfg("retrieval", "k"),
                                  requirements=requirements)

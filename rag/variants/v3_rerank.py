"""V3 cross-encoder reranking (retrieval group, required).

For each requirement: take the top hybrid (BM25 + dense, RRF) candidates, then let an open
cross-encoder (config models.reranker, CPU/ONNX via fastembed) re-score each (requirement, chunk)
pair. A cross-encoder reads query and chunk together, so it is more precise at small k than
cosine similarity, but it is slower; that is why it only sees `pool` candidates.
The per-requirement reranked lists are then merged with reciprocal rank fusion, like V1."""
from __future__ import annotations

from rag.index.indexes import Index, rerank
from rag.variants.common import heuristic_requirements, hybrid_ranking, rrf, to_items


def retrieve(job: dict, index: Index, k: int = 5, requirements: list[str] | None = None,
             pool: int = 20):
    title = job.get("title", "")
    rankings = []
    for req in requirements or heuristic_requirements(job):
        query = f"{title}: {req}"
        cands = [cid for cid, _ in hybrid_ranking(index, [query])[:pool]]
        scores = rerank(query, [index.texts[c] for c in cands])
        ranked = sorted(zip(cands, scores, strict=True), key=lambda x: -x[1])
        rankings.append([c for c, _ in ranked])
    return to_items(index, rrf(rankings), k)

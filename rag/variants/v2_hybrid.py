"""V2 hybrid (retrieval group, required): BM25 + dense, fused with reciprocal rank fusion.
Exact library names ("Prisma", "Polaris", "Fargate") are where BM25 beats the embedding.
decompose=True runs one hybrid query per requirement; decompose=False (ablation
`v2_hybrid_whole`) uses the whole post as a single query."""
from rag.index.indexes import Index
from rag.variants.common import heuristic_requirements, hybrid_ranking, job_query, to_items


def candidates(job: dict, index: Index, requirements: list[str] | None = None,
               decompose: bool = True) -> list[tuple[int, float]]:
    if decompose:
        queries = [f"{job.get('title', '')}: {r}"
                   for r in (requirements or heuristic_requirements(job))]
    else:
        queries = [job_query(job)]
    return hybrid_ranking(index, queries)


def retrieve(job: dict, index: Index, k: int = 5, requirements: list[str] | None = None,
             decompose: bool = True):
    return to_items(index, candidates(job, index, requirements, decompose), k)

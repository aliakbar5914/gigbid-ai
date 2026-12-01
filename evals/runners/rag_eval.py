"""Offline retrieval eval over every variant: zero paid calls (open CPU embeddings + the fake
LLM for HyDE). Writes evals/results/rag_eval.json (+ .csv).

    python -m evals.runners.rag_eval [--split dev|test|all] [--variants v0_naive,v2_hybrid]

Metrics per variant against gold evidence ids: Recall@5, MRR, nDCG@10, seconds per job.
For the corrective variants it also reports the *refusal* behaviour that ranking metrics miss:
  claim_rate_irrelevant : share of requirements graded claimable (strong/partial) on jobs whose
                          gold evidence list is empty (lower is better: nothing to claim there)
  claim_rate_relevant   : same share on jobs that do have gold evidence (higher is better)
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import time

from agent.config import ROOT
from rag.index.indexes import get_index
from rag.retriever import VARIANTS, search
from rag.variants.common import heuristic_requirements

OUT = ROOT / "evals/results"


def load_jobs() -> dict[str, dict]:
    jobs = {}
    for f in ["data/processed/jobs_real_dev.json", "data/processed/jobs_real_test.json",
              "data/gigsim_seed/jobs_synthetic.json"]:
        for j in json.loads((ROOT / f).read_text(encoding="utf-8")):
            jobs[j["job_id"]] = j
    return jobs


def load_gold() -> dict[str, dict]:
    gold = json.loads((ROOT / "evals/datasets/gold_real.json").read_text(encoding="utf-8"))
    gold.update(json.loads((ROOT / "data/gigsim_seed/gold_synthetic.json")
                           .read_text(encoding="utf-8")))
    return gold


def metrics(ranked: list[str], gold: list[str]) -> dict:
    g = set(gold)
    r5 = len(g & set(ranked[:5])) / len(g)
    mrr = next((1 / (i + 1) for i, x in enumerate(ranked) if x in g), 0.0)
    dcg = sum(1 / math.log2(i + 2) for i, x in enumerate(ranked[:10]) if x in g)
    idcg = sum(1 / math.log2(i + 2) for i in range(min(len(g), 10)))
    return {"recall@5": r5, "mrr": mrr, "ndcg@10": dcg / idcg}


def claim_rates(jobs: dict, gold: dict, ids_rel: list[str], ids_irr: list[str], mode: str):
    from rag.variants.v8_corrective import retrieve_with_coverage

    def rate(ids):
        tot = claim = 0
        for jid in ids:
            cov = retrieve_with_coverage(jobs[jid], get_index(), k=10, mode=mode)["coverage"]
            tot += len(cov)
            claim += sum(c["strength"] != "none" for c in cov.values())
        return round(claim / tot, 3) if tot else None
    return {"claim_rate_relevant": rate(ids_rel), "claim_rate_irrelevant": rate(ids_irr)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="all")
    ap.add_argument("--variants", default=",".join(VARIANTS))
    args = ap.parse_args()
    jobs, gold = load_jobs(), load_gold()
    in_split = [j for j, g in gold.items() if args.split == "all" or g["split"] == args.split]
    ids = [j for j in in_split if gold[j].get("relevant_evidence")]
    irrelevant = [j for j in in_split if not gold[j].get("relevant_evidence")]
    get_index()  # build / load the embedding cache once
    results, per_job = {}, []
    for v in args.variants.split(","):
        rows, t0 = [], time.perf_counter()
        for jid in ids:
            ranked = [x["id"] for x in search(jobs[jid], variant=v, k=10)]
            m = metrics(ranked, gold[jid]["relevant_evidence"])
            rows.append(m)
            per_job.append({"variant": v, "job_id": jid, "top5": ranked[:5],
                            "gold": gold[jid]["relevant_evidence"],
                            "n_req": len(heuristic_requirements(jobs[jid])), **m})
        secs = (time.perf_counter() - t0) / max(len(ids), 1)
        res = {"n_jobs": len(rows),
               **{k: round(sum(r[k] for r in rows) / len(rows), 3) if rows else None
                  for k in ["recall@5", "mrr", "ndcg@10"]},
               "secs_per_job": round(secs, 3)}
        if v.startswith("v8_"):
            res.update(claim_rates(jobs, gold, ids, irrelevant, VARIANTS[v][1]["mode"]))
        results[v] = res
        print(f"{v:<20} {res}", flush=True)
    best = max(results, key=lambda v: (results[v]["recall@5"] or 0, results[v]["ndcg@10"] or 0))
    OUT.mkdir(parents=True, exist_ok=True)
    payload = {"split": args.split, "llm_backend": "fake (deterministic HyDE), 0 paid calls",
               "embeddings": "BAAI/bge-small-en-v1.5 (fastembed, CPU)",
               "n_jobs_with_gold_evidence": len(ids), "n_jobs_without_gold_evidence":
                   len(irrelevant), "best_by_recall@5": best, "variants": results,
               "per_job": per_job}
    (OUT / "rag_eval.json").write_text(json.dumps(payload, indent=1))
    with (OUT / "rag_eval.csv").open("w", newline="") as f:
        w = csv.writer(f)
        cols = ["n_jobs", "recall@5", "mrr", "ndcg@10", "secs_per_job", "claim_rate_relevant",
                "claim_rate_irrelevant"]
        w.writerow(["variant", *cols])
        for v, r in results.items():
            w.writerow([v, *[r.get(c) for c in cols]])
    print("best by Recall@5:", best)


if __name__ == "__main__":
    main()

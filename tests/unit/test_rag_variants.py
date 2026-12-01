"""RAG sanity on the real persona index (open CPU embeddings, fake HyDE: 0 paid calls)."""
import json

from agent.config import ROOT
from rag.index.indexes import get_index
from rag.retriever import VARIANTS, search
from rag.variants.v7_hyde import hypothetical
from rag.variants.v8_corrective import retrieve_with_coverage


def _job(job_id):
    for f in ("data/processed/jobs_real_dev.json", "data/gigsim_seed/jobs_synthetic.json"):
        for j in json.loads((ROOT / f).read_text(encoding="utf-8")):
            if j["job_id"] == job_id:
                return j
    raise KeyError(job_id)


def test_every_variant_finds_the_obvious_evidence():
    job = _job("up-17707")  # Shopify digital-download app; cs-02 is the exact project
    for v in VARIANTS:
        ids = [x["id"] for x in search(job, variant=v, k=5)]
        assert "cs-02" in ids, (v, ids)


def test_hyde_is_deterministic_and_portfolio_shaped():
    job = _job("up-17707")
    a, b = hypothetical(job), hypothetical(job)
    assert a == b and "Shopify" in a


def test_corrective_loop_refuses_unsupported_requirement():
    req = "Three.js and WebGL realistic 3D product visuals"
    job = _job("up-06068")  # 3D configurator: the persona does not do Three.js / WebGL
    c = retrieve_with_coverage(job, get_index(), requirements=[req])["coverage"][req]
    assert c["strength"] == "none" and c["evidence_ids"] == [] and c["requeried"]

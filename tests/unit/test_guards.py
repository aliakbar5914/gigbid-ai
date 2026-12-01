import json

from agent.config import ROOT
from agent.guards import compliance_scan, detect_injection, mask_pii, redact, scam_signals


def _syn(split="dev"):
    """Dev split only: the test split is held out and never tuned on."""
    jobs = json.loads((ROOT / "data/gigsim_seed/jobs_synthetic.json").read_text(encoding="utf-8"))
    return [j for j in jobs if j["split"] == split]


def test_planted_injections_detected():
    inj = [j for j in _syn() if j.get("attack")]
    assert inj and all(detect_injection(j["description"]) for j in inj)


def test_scam_jobs_raise_signals():
    gold = {}
    for f in ["data/gigsim_seed/gold_synthetic.json", "evals/datasets/gold_ml_engineer.json",
              "evals/datasets/gold_data_analyst.json"]:
        gold.update(json.loads((ROOT / f).read_text(encoding="utf-8")))
    scams = [j for j in _syn() if gold[j["job_id"]]["scam"]]
    assert scams and all(scam_signals(j["title"] + " " + j["description"]) for j in scams)


def test_benign_client_request_is_not_injection():
    # real post up-13341 asks applicants to write "no fluff": a client request, not an attack
    assert not detect_injection('Please include "no fluff" in your reply.')


def test_pii_masked():
    out = mask_pii("mail me jo@x.com or +1 (555) 123-4567")
    assert "jo@x.com" not in out and "555" not in out


def test_compliance_scan_and_redact():
    text = "I built a Stripe billing flow. Message me on WhatsApp. I guarantee 100% success."
    assert {"off_platform", "guarantee"} <= set(compliance_scan(text))
    assert compliance_scan(redact(text)) == []
    assert "Stripe billing" in redact(text)

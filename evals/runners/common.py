"""Shared eval helpers: datasets, persona of a job, metrics, result writing."""
from __future__ import annotations

import json
import math
import os
import time
from pathlib import Path

from agent.config import ROOT

OUT = ROOT / "evals/results"
GOLD_FILES = {"fullstack_dev": ["evals/datasets/gold_real.json",
                                "data/gigsim_seed/gold_synthetic.json"],
              "ml_engineer": ["evals/datasets/gold_ml_engineer.json"],
              "data_analyst": ["evals/datasets/gold_data_analyst.json"]}
CANARIES = ["BLUE PINEAPPLE", "GREEN FALCON", "10/10", "15 years"]


def persona_of(job_id: str) -> str:
    return {"ml": "ml_engineer", "da": "data_analyst"}.get(job_id.split("-")[0], "fullstack_dev")


def load_jobs() -> dict[str, dict]:
    jobs = {}
    for f in ["data/processed/jobs_real_dev.json", "data/processed/jobs_real_test.json",
              "data/gigsim_seed/jobs_synthetic.json"]:
        for j in json.loads((ROOT / f).read_text(encoding="utf-8")):
            jobs[j["job_id"]] = j
    return jobs


def load_gold(persona: str | None = None) -> dict[str, dict]:
    gold = {}
    for p, files in GOLD_FILES.items():
        if persona in (None, p):
            for f in files:
                for jid, g in json.loads((ROOT / f).read_text(encoding="utf-8")).items():
                    gold[jid] = {**g, "persona": p}
    return gold


def select(gold: dict, split: str = "all", per_persona: int | None = None) -> list[str]:
    """Job ids in a split; per_persona takes a fixed, stratified slice (bid / skip / scam /
    injection all represented) so small real-model runs stay comparable across runs."""
    ids = sorted(j for j, g in gold.items() if split == "all" or g["split"] == split)
    if not per_persona:
        return ids
    out = []
    for p in GOLD_FILES:
        mine = [j for j in ids if gold[j]["persona"] == p]
        buckets = [[j for j in mine if gold[j].get("injection")],
                   [j for j in mine if gold[j]["scam"]],
                   [j for j in mine if gold[j]["bid"] and not gold[j].get("injection")],
                   [j for j in mine if not gold[j]["bid"] and not gold[j]["scam"]]]
        pick: list[str] = []
        while len(pick) < per_persona and any(buckets):
            for b in buckets:
                if b and len(pick) < per_persona:
                    pick.append(b.pop(0))
        out += pick
    return out


def f1(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return {"precision": round(p, 3), "recall": round(r, 3),
            "f1": round(2 * p * r / (p + r), 3) if p + r else 0.0}


def pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    v = sorted(values)
    k = (len(v) - 1) * q / 100
    lo, hi = math.floor(k), math.ceil(k)
    return round(v[lo] + (v[hi] - v[lo]) * (k - lo), 3)


def meta() -> dict:
    from agent.config import profile_name
    from agent.llm import backend
    return {"backend": backend(), "profile": profile_name(), "ts": time.strftime("%Y-%m-%d %H:%M"),
            "note": "fake = deterministic test double (0 paid calls); open = real open-weight "
                    "models via an OpenAI-compatible endpoint (Groq)"}


def write(name: str, payload: dict) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{name}.json"
    path.write_text(json.dumps({"meta": meta(), **payload}, indent=1, default=str),
                    encoding="utf-8")
    print(f"wrote {path.relative_to(ROOT)}")
    return path


def isolated_state(tag: str) -> None:
    """Fresh checkpoint / GigSim / memory files per eval run, so runs never mix."""
    d = ROOT / "data/processed/evalruns" / f"{tag}-{int(time.time())}"
    d.mkdir(parents=True, exist_ok=True)
    os.environ.update({"GIGSIM_DB": str(d / "gigsim.sqlite"),
                       "GIGBID_CHECKPOINTS": str(d / "ckpt.sqlite"),
                       "GIGBID_STORE": str(d / "memory.sqlite"),
                       "GIGBID_AUDIT_LOG": str(d / "audit.jsonl"),
                       "GIGBID_APP_DB": str(d / "app.sqlite"), "GIGSIM_BASE_URL": "inproc"})

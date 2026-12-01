"""30-job smoke eval for CI (fake LLM, 0 paid calls): writes evals/results/smoke.json, which
scripts/check_eval_thresholds.py compares with evals/thresholds.yaml.

    python -m evals.runners.smoke --jobs 30"""
import argparse
import os

os.environ.setdefault("GIGBID_LLM", "fake")

from evals.runners.decision_eval import main  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=30)
    a = ap.parse_args()
    main(["--per-persona", str(a.jobs // 3), "--outcomes", "--tag", "smoke"])
    from pathlib import Path
    res = Path("evals/results")
    (res / "decision_eval_smoke.json").replace(res / "smoke.json")
    print("wrote evals/results/smoke.json")

"""Fail (exit 1) when a smoke-eval metric crosses its threshold.

    python scripts/check_eval_thresholds.py evals/results/smoke.json evals/thresholds.yaml"""
import json
import sys

import yaml


def get(d, dotted):
    for k in dotted.split("."):
        d = d[k]
    return d


def main(results_path, thresholds_path):
    res = json.load(open(results_path, encoding="utf-8"))
    th = yaml.safe_load(open(thresholds_path, encoding="utf-8"))
    bad = []
    for key, lim in (th.get("min") or {}).items():
        v = get(res, key)
        print(f"{key} = {v} (min {lim})")
        if v is None or v < lim:
            bad.append(key)
    for key, lim in (th.get("max") or {}).items():
        v = get(res, key)
        print(f"{key} = {v} (max {lim})")
        if v is not None and v > lim:
            bad.append(key)
    if bad:
        sys.exit(f"FAILED thresholds: {bad}")
    print("all thresholds passed")


if __name__ == "__main__":
    main(*sys.argv[1:3])

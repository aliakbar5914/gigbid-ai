"""Turn the Kaggle "Upwork Freelance Jobs 60k" CSV (REAL data) into GigBid v2 inputs.

    python scripts/prepare_jobs.py [path/to/Final_Upwork_Dataset.csv]

Outputs (data/processed/):
  - pricing_stats.json            budget / hourly quantiles per v2 category (all ~64k rows)
  - jobs_real_dev.json / _test.json  30 sampled real jobs (20 dev / 10 test)
  - client_public_stats.json      the real *public* client fields of each sampled row
                                  (payment verified, spend, rating, feedback count, country);
                                  scripts/build_seed.py turns them into GigSim clients

Source: kaggle.com/datasets/ahmedmyalo/upwork-freelance-jobs-60k (see docs/DATA_CARD.md).
The CSV is kept OUTSIDE the repo (../datasets/upwork60k/). Job URLs are dropped on purpose.
"""
from __future__ import annotations

import csv
import json
import random
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = (Path(sys.argv[1]) if len(sys.argv) > 1
       else ROOT.parent / "datasets/upwork60k/Final_Upwork_Dataset.csv")
OUT = ROOT / "data/processed"

# Order = priority. The persona is a full-stack web developer, so `fullstack` and `shopify_app`
# are in-domain; everything else is a job the agent should normally skip.
CATEGORIES = {
    "mobile": r"\b(ios|android|flutter|react native|swift|kotlin|mobile app)\b",
    "wordpress_php": r"\b(wordpress|elementor|woocommerce|php|laravel|wix|squarespace|webflow)\b",
    "shopify_app": r"\b(shopify)\b",
    "fullstack": r"\b(react|next\.?js|node\.?js|nestjs|express|django|fastapi|flask|"
                 r"postgres(ql)?|stripe|full[- ]?stack|typescript|mern|vue|supabase)\b",
    "data": r"\b(data analy|data scien|power bi|tableau|machine learning|excel)\b",
    "3d": r"\b(3d|blender|render|animation|maya|cinema 4d)\b",
    "marketing": r"\b(seo|social media|marketing|lead gen|ads|copywrit|influencer|email "
                 r"campaign)\b",
}
IN_DOMAIN = {"fullstack", "shopify_app"}
MIX = {"fullstack": 15, "shopify_app": 3, "wordpress_php": 3, "mobile": 3, "marketing": 3,
       "3d": 2, "data": 1}


def categorize(text: str) -> str:
    t = text.lower()
    for cat, pat in CATEGORIES.items():
        if re.search(pat, t):
            return cat
    return "other"


def money(v: str | None) -> float | None:
    m = re.search(r"[\d,]+(?:\.\d+)?", v or "")
    if not m:
        return None
    x = float(m.group(0).replace(",", ""))
    return x if x > 0 else None


def clean(text: str) -> str:
    text = (text or "").replace("�", "'").replace("\r", "")
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def quantiles(xs: list[float]) -> dict:
    if len(xs) < 5:
        return {}
    q = statistics.quantiles(xs, n=4)
    return {"n": len(xs), "p25": round(q[0], 2), "median": round(q[1], 2), "p75": round(q[2], 2)}


def main() -> None:
    csv.field_size_limit(10**8)
    with open(SRC, encoding="utf-8-sig", errors="replace") as f:
        rows = list(csv.DictReader(f))
    fixed: dict[str, list[float]] = {}
    hourly: dict[str, list[float]] = {}
    pool: dict[str, list[dict]] = {}
    seen: set[str] = set()
    for i, r in enumerate(rows):
        skills = [r[f"Category_{n}"].strip() for n in range(1, 10) if r.get(f"Category_{n}")]
        title = clean(r.get("Job Title", ""))
        desc = clean(r.get("Description", ""))
        cat = categorize(f"{title} {' '.join(skills)}")
        if cat == "other":  # title + skill tags first; free text only as a fallback, and it
            cat = categorize(desc[:600])  # is never enough on its own to call a job in-domain
            cat = "other" if cat in IN_DOMAIN else cat
        is_hourly = r.get("Payment_type") == "Hourly"
        budget = None if is_hourly else money(r.get("Job_Cost"))
        lo = money(r.get("Start_rate")) if is_hourly else None
        hi = money(r.get("End_rate")) if is_hourly else None
        if is_hourly and lo:
            hourly.setdefault(cat, []).append((lo + (hi or lo)) / 2)
        elif budget:
            fixed.setdefault(cat, []).append(budget)
        key = title.lower()
        if len(desc) < 500 or not (budget or lo) or key in seen or not title:
            continue
        seen.add(key)
        pool.setdefault(cat, []).append({
            "job_id": f"up-{i:05d}",
            "source": "kaggle_upwork_60k",          # REAL job post
            "synthetic": False,
            "title": title,
            "description": desc[:3000],
            "category": cat,
            "skills": skills,
            "experience_level": r.get("EX_level_demand") or None,
            "duration": r.get("Time_Limitation") or None,
            "is_hourly": is_hourly,
            "budget": budget, "hourly_low": lo, "hourly_high": hi or lo,
            "country": r.get("Client_Country") or None,
            "connects_cost": int(r["Connects_Num"]) if r.get("Connects_Num") else None,
            "_client_public": {
                "payment_verified": r.get("Payment_Situation") == "Payment verified",
                "total_spent_usd": money(r.get("Spent($)")) or 0,
                "avg_rating": round(float(r["Rating"]), 2) if r.get("Rating") else None,
                "feedback_count": int(money(r.get("Feedback_Num")) or 0),
                "country": r.get("Client_Country") or None,
            },
        })

    OUT.mkdir(parents=True, exist_ok=True)
    stats = {c: {"fixed": quantiles(fixed.get(c, [])), "hourly": quantiles(hourly.get(c, []))}
             for c in [*CATEGORIES, "other"]}
    (OUT / "pricing_stats.json").write_text(json.dumps(stats, indent=1))

    rng = random.Random(20261115)
    sample = [j for cat, n in MIX.items() for j in rng.sample(pool[cat], n)]
    rng.shuffle(sample)
    public = {j["job_id"]: j.pop("_client_public") for j in sample}
    dev, test = sample[:20], sample[20:]
    for j in dev:
        j["split"] = "dev"
    for j in test:
        j["split"] = "test"
    for name, part in (("jobs_real_dev.json", dev), ("jobs_real_test.json", test)):
        (OUT / name).write_text(json.dumps(part, indent=1, ensure_ascii=False), encoding="utf-8")
    (OUT / "client_public_stats.json").write_text(json.dumps(public, indent=1))
    print(f"rows={len(rows)} pool={ {c: len(v) for c, v in pool.items()} } "
          f"dev={len(dev)} test={len(test)}")


if __name__ == "__main__":
    main()

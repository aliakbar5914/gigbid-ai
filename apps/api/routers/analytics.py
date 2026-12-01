"""Analytics: reply / hire rate by category, Connects spent vs outcomes, cost and latency per
proposal, top rejection reasons. Computed only from this user's own runs (no invented data)."""
from __future__ import annotations

from collections import Counter, defaultdict

from fastapi import APIRouter, Depends

from apps.api import db
from apps.api.auth.security import current_user

router = APIRouter(prefix="/api/analytics", tags=["analytics"])
SENT = {"submitted", "replied", "interview", "hired", "lost"}


def pct(values: list[float], p: float) -> float | None:
    if not values:
        return None
    v = sorted(values)
    return round(v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))], 3)


@router.get("")
def analytics(user: dict = Depends(current_user)) -> dict:
    runs = db.list_runs(user["id"], "job")
    by_cat: dict[str, Counter] = defaultdict(Counter)
    for r in runs:
        if r["status"] in SENT:
            c = by_cat[r["category"] or "other"]
            c["sent"] += 1
            c["replied"] += r["status"] in {"replied", "interview", "hired"}
            c["hired"] += r["status"] == "hired"
    categories = [{"category": k, "sent": v["sent"],
                   "reply_rate": round(v["replied"] / v["sent"], 3),
                   "hire_rate": round(v["hired"] / v["sent"], 3)} for k, v in by_cat.items()]
    sent = [r for r in runs if r["status"] in SENT]
    lat = [r["latency_s"] for r in runs if r["latency_s"]]
    prop_cost = [r["cost_usd"] or 0 for r in sent]
    reasons = Counter((x["reason"] or "(no reason)").strip().lower()[:80] for x in db.q(
        "select reason from rejections where user_id=?", (user["id"],)))
    return {
        "jobs_analysed": len(runs),
        "decisions": dict(Counter(r["action"] or "pending" for r in runs)),
        "categories": categories,
        "connects": {"spent": sum(r["connects"] or 0 for r in sent),
                     "proposals": len(sent),
                     "replies": sum(r["status"] in {"replied", "interview", "hired"}
                                    for r in sent),
                     "hires": sum(r["status"] == "hired" for r in sent)},
        "latency_s": {"p50": pct(lat, 50), "p95": pct(lat, 95), "n": len(lat)},
        "cost_usd_per_proposal": {"mean": round(sum(prop_cost) / len(prop_cost), 6)
                                  if prop_cost else None, "n": len(prop_cost)},
        "tokens_per_job": round(sum(r["tokens"] or 0 for r in runs) / len(runs))
        if runs else None,
        "top_rejection_reasons": reasons.most_common(5),
    }

"""Deterministic stand-in for the LLM (backend=fake). Produces schema-valid, plausible outputs
from the same inputs the real prompt gets, so the whole graph, the tests and the retrieval eval
run with 0 paid calls. It is a test double, not a quality baseline: any quality number that
matters must be re-measured with a real (open) model."""
from __future__ import annotations

import html
import re
from typing import Any

from pydantic import BaseModel

from agent import handoffs as H
from agent.guards import SCAM_PATTERNS as SCAM, detect_injection

# Persona's "does not do" list, matched on title + skill tags only (a Django API *for* a
# Flutter app is still in-domain).
OFF_DOMAIN = (r"\b(flutter|react native|swift|kotlin|ios|android|wordpress|php|laravel|"
              r"three\.?js|webgl|3d|animation|graphic design|seo|social media|media buyer|"
              r"marketing|ads|data entry|adobe analytics|industrial design|qwik|mitosis|"
              r"builder\.io|codeigniter|unity|game)\b")

# HyDE glossary: how an LLM would typically expand a requirement into the vocabulary of the
# ideal evidence. Deterministic so the eval is repeatable; documented as an optimistic proxy.
HYDE_GLOSSARY = [
    (r"shopify", "Shopify app Remix Polaris Admin GraphQL API merchants embedded app"),
    (r"download|digital product|pdf", "signed expiring download links orders/paid webhook S3"),
    (r"stripe|payment|checkout|subscription|billing|paypal|invoice",
     "Stripe Billing subscriptions Checkout webhooks idempotent invoices receipts"),
    (r"\btest|tdd|jest|qa\b", "Jest Supertest test cases OpenAPI coverage GitHub Actions"),
    (r"mongo|index|query|search|performance|optimi|slow",
     "MongoDB Atlas compound indexes explain plans aggregation facet latency"),
    (r"django|drf", "Django REST Framework serializers viewsets JWT OpenAPI schema"),
    (r"\bapi|endpoint|rest\b|backend|back-end", "REST API endpoints authentication OpenAPI"),
    (r"aws|lambda|fargate|ecs|terraform|deploy|ci/cd|infrastructure|devops|docker",
     "Terraform ECS Fargate Lambda GitHub Actions deploy Docker"),
    (r"react|front-?end|\bui\b|component|figma|responsive|next|tailwind|css|vue",
     "reusable responsive React components Next.js Tailwind Figma"),
    (r"excel|spreadsheet|csv|import|postgres|sql",
     "pandas openpyxl import PostgreSQL validation cell reference transaction"),
    (r"chart|dashboard|visuali|diagram|json|report", "Recharts dashboard JSON endpoints charts"),
    (r"marketplace|booking|tutor|lesson|schedul",
     "marketplace bookings Stripe Connect payouts availability"),
    (r"email|notification|remind", "transactional emails receipts reminders"),
    (r"llm|gpt|chatgpt|openai|\bai\b|prompt|inference|machine learning|model",
     "FastAPI prompt templates model calls background jobs streaming"),
    (r"auth|login|access|permission", "JWT authentication API keys permissions"),
    (r"node|express|javascript|typescript", "Node.js Express TypeScript"),
]


def _text(job: dict) -> str:
    return html.unescape(f"{job.get('title', '')} {job.get('description', '')}")


def fake_response(schema: type[BaseModel], ctx: dict[str, Any]) -> BaseModel:
    return FAKES[schema.__name__](ctx)


def _jobspec(c):
    from rag.variants.common import heuristic_requirements
    j = c["job"]
    return H.JobSpec(
        job_id=j["job_id"], title=j["title"], category=j.get("category", "other"),
        requirements=heuristic_requirements(j), required_skills=list(j.get("skills") or [])[:8],
        budget_type="hourly" if j.get("is_hourly") else "fixed" if j.get("budget") else "unknown",
        budget_min=j.get("hourly_low") if j.get("is_hourly") else j.get("budget"),
        budget_max=j.get("hourly_high") if j.get("is_hourly") else j.get("budget"),
        timeline=j.get("duration"),
        screening_questions=re.findall(r"[^.?!\n]{10,}\?", j.get("description", ""))[:3])


def client_quality(cl: dict | None) -> float:
    if not cl:
        return 0.5
    return round(min(1.0, 0.2 + 0.3 * bool(cl.get("payment_verified"))
                     + 0.3 * min((cl.get("total_spent_usd") or 0) / 10000, 1)
                     + 0.2 * (cl.get("hire_rate") or 0)), 2)


def _risk(c):
    t = _text(c["job"]).lower()
    flags = [f for f, p in SCAM.items() if re.search(p, t)]
    inj = bool(detect_injection(t))
    q = client_quality(c.get("client"))
    score = min(1.0, 0.35 * len(flags) + (0.3 if q < 0.3 else 0))
    return H.RiskReport(score=round(score, 2), client_quality=q,
                        is_scam=len(flags) >= 2 or (len(flags) == 1 and q < 0.3),
                        flags=flags + (["prompt_injection"] if inj else []),
                        injection_detected=inj, explanation="heuristic (fake LLM)")


def _fit(c):
    cov = c.get("coverage", {})
    matches = [H.RequirementMatch(requirement=r, evidence_ids=v["evidence_ids"][:3],
                                  strength=v["strength"]) for r, v in cov.items()]
    w = {"strong": 1.0, "partial": 0.5, "none": 0.0}
    score = sum(w[m.strength] for m in matches) / max(len(matches), 1)
    job = c.get("job", {})
    kws = (c.get("profile") or {}).get("off_domain_keywords")
    pattern = r"\b(" + "|".join(re.escape(k) for k in kws) + ")" if kws else OFF_DOMAIN
    if re.search(pattern, f"{job.get('title', '')} {' '.join(job.get('skills') or [])}".lower()):
        score *= 0.4
    return H.FitReport(score=round(score, 2), matches=matches,
                       missing=[m.requirement for m in matches if m.strength == "none"],
                       reasons="coverage-based (fake LLM)")


def _draft(c):
    spec, ev = c.get("job_spec", {}), c.get("evidence", {})
    brief = c.get("client_brief") or {}
    claimable = [e for e in ev.values() if e.get("claimable", True) and e["type"] != "review"]
    claims, lines = [], []
    for e in claimable[:3]:
        s = (f"My {e['type'].replace('_', ' ')} \"{e['title']}\" covers closely related work."
             if e["type"] != "cv" else "My CV lists the core stack you mention.")
        claims.append(H.Claim(text=s, evidence_ids=[e["id"]]))
        lines.append(s)
    reqs = spec.get("requirements") or [spec.get("title", "the project")]
    title = (spec.get("title") or "").lower()
    focus = next((r for r in reqs if r.lower().strip(". ") != title.strip()), reqs[0])
    focus = re.sub(r"\s+", " ", focus)[:120].rstrip(".")
    talk = (brief.get("talking_points") or [""])[0]
    body = (f"You need {spec.get('title', 'this project').lower()} done properly, starting with "
            f"\"{focus}\". " + " ".join(lines) + " "
            + (f"{talk} " if talk else "")
            + "I would begin with a short scoping call, agree milestones, and ship a working "
            "first version early so you can react to real screens instead of a spec. Code stays "
            "typed, tested and documented so your team can maintain it after hand-over. "
            + ("I tightened this draft based on review feedback. " if c.get("revision") else "")
            + "Which part matters most to you in the first week?")
    return H.ProposalDraft(job_id=spec.get("job_id", ""), cover_letter=body, claims=claims,
                           screening_answers=["Answered from portfolio evidence; happy to "
                                              "expand on a call."] *
                           len(spec.get("screening_questions", [])),
                           revision=c.get("revision", 0))


def _verify(c):
    ev = c.get("evidence_map", {})
    return H.ClaimVerification(checks=[
        H.ClaimCheck(claim=x["claim"], evidence_ids=x["evidence_ids"],
                     verdict="supported" if all(e in ev for e in x["evidence_ids"])
                     else "unsupported") for x in c.get("claims", [])])


def _critique(c):
    words = len(c.get("draft", "").split())
    issues = [] if 70 <= words <= 260 else [f"length {words} words outside 70-260"]
    if re.match(r"\s*(dear|hi there|hello,? i am|i am passionate)", c.get("draft", ""), re.I):
        issues.append("generic opening")
    return H.Critique(approve=not issues, personalisation=4, grounding=4, issues=issues)


def _compliance(c):
    pre = c.get("precheck", [])
    return H.ComplianceVerdict(allowed=not pre, violations=pre)


def _reply(c):
    last = (c.get("thread", {}).get("messages") or [{}])[-1].get("text", "").lower()
    if re.search(SCAM["off_platform_contact"] + "|" + SCAM["off_platform_payment"], last):
        return H.ReplyDraft(intent="scam_signal", reply="Thanks! I keep all communication and "
                            "payments on the platform, so let's continue here.")
    if re.search(r"\b(call|talk|interview|meet|thursday|monday|available)\b", last):
        return H.ReplyDraft(intent="interview_request", reply="Happy to talk. Here are times "
                            "that work for me:", propose_slots=True)
    if re.search(r"\b(price|rate|budget|discount|cheaper|lower)\b", last):
        return H.ReplyDraft(intent="negotiation", reply="I can adjust scope to fit your budget, "
                            "but my rate reflects the work involved.")
    return H.ReplyDraft(intent="question", reply="Good question. Based on my past work, here is "
                        "how I would approach it.")


def _hyde(c):
    reqs = c.get("requirements") or []
    focus = c.get("focus") or ""
    src = (focus or " ".join(reqs) or c.get("job_title", "")).lower()
    terms = [exp for pat, exp in HYDE_GLOSSARY if re.search(pat, src)]
    what = focus or "; ".join(reqs[:3]) or c.get("job_title", "this project")
    text = (f"For a client with a similar need ({what}) I built and shipped the solution end to "
            f"end. " + (" ".join(f"The work used {t}." for t in terms) if terms else "")
            + " The project was delivered with tests and documentation.")
    return H.HypotheticalProposal(text=text, key_terms=terms)


def _client_brief(c):
    cl = c.get("client") or {}
    spent = cl.get("total_spent_usd") or 0
    tier = "new" if not spent else "low" if spent < 2000 else "mid" if spent < 20000 else "high"
    hist = cl.get("job_history") or []
    budgets = [h["budget_usd"] for h in hist if h.get("budget_usd")]
    flags = []
    if not cl.get("payment_verified"):
        flags.append("payment not verified")
    if cl.get("feedback_count", 0) == 0:
        flags.append("no feedback history")
    themes = ["pays promptly" if any("paid" in r.lower() for r in cl.get("freelancer_reviews", []))
              else None,
              "clear briefs" if any("clear" in r.lower() or "knew what" in r.lower()
                                    for r in cl.get("freelancer_reviews", [])) else None]
    themes = [t for t in themes if t]
    points = []
    if hist:
        points.append(f"You have hired for similar work before ({hist[0]['title'].lower()}), so "
                      "I will keep hand-over notes compatible with your past projects.")
    if "clear briefs" in themes:
        points.append("Freelancers mention your clear briefs; I will mirror that with a short "
                      "written plan before coding.")
    return H.ClientBrief(
        client_id=cl.get("client_id"),
        summary=(f"{tier} spender (${spent:,.0f}), {cl.get('jobs_posted', 0)} jobs posted, "
                 f"hire rate {cl.get('hire_rate', 0):.0%}, "
                 f"{'verified' if cl.get('payment_verified') else 'unverified'} payment."),
        spend_tier=tier, payment_verified=bool(cl.get("payment_verified")),
        hire_rate=cl.get("hire_rate"),
        typical_budget_usd=round(sum(budgets) / len(budgets), 2) if budgets else None,
        past_job_titles=[h["title"] for h in hist], review_themes=themes, red_flags=flags,
        talking_points=points, sources=c.get("sources", []))


def _client(c):
    from gigsim.client_sim import heuristic_decision
    return heuristic_decision(c.get("prefs", {}), c.get("proposal", {}))


def _paragraph(c):
    """Deterministic rewrite: drop a warm-up first sentence, keep the rest unchanged."""
    sents = re.split(r"(?<=[.!?])\s+", c.get("paragraph", "").strip())
    return H.Paragraph(text=" ".join(sents[1:]) if len(sents) > 1 else " ".join(sents))


FAKES = {"Paragraph": _paragraph, "JobSpec": _jobspec, "RiskReport": _risk, "FitReport": _fit,
         "ProposalDraft": _draft,
         "ClaimVerification": _verify, "Critique": _critique, "ComplianceVerdict": _compliance,
         "ReplyDraft": _reply, "ClientDecision": _client, "HypotheticalProposal": _hyde,
         "ClientBrief": _client_brief}

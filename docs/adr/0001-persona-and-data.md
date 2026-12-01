# ADR 0001: Full-stack web developer persona, Upwork 60k dataset

**Status:** accepted. **Differs from v1** (AI/ML engineer, Upwork 2024 50k).

**Context.** v2 has to be a different solution of the same assignment. The persona sets the
retrieval vocabulary, the in-domain/off-domain boundary, and what a "fair" price is.

**Decision.** The persona is a fictional full-stack web developer (React/Next.js, Node,
Django/FastAPI, Postgres, Stripe, Shopify apps). Real jobs come from the Kaggle "Upwork
Freelance Jobs 60k" dataset: 30 sampled posts (20 dev / 10 test), with in-domain categories
decided from title and skill tags only. The synthetic corpus is deliberately smaller than v1's
(8 case studies, 3 repos, 6 reviews, 20 proposals). Client public stats come from the real row;
everything else about clients is synthetic.

**Consequences.** The 60k data carries real Connects costs and real client spend/verification,
which feed GigSim and the risk assessor. A small corpus makes retrieval easy, so absolute
numbers are optimistic. Many in-domain real jobs have budgets far below the floor, which
exercises pricing (they become `watch`).

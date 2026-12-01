# ADR 0003: V8 corrective subgraph with a V7 HyDE re-query

**Status:** accepted (dev + test retrieval eval, fake HyDE). **Differs from v1** (v1 shipped
plain hybrid; its V8 graded with a cross-encoder).

**Context.** The assignment requires V0, a query-group and a retrieval-group variant, and V8
or V9. The writer must never claim unsupported experience, and ranking metrics alone don't
measure that.

**Decision.** Implement V0, V1, V2 (plus a whole-post ablation), V7 HyDE, V8 with an expanded
re-query, and V8 with a HyDE re-query, all behind a config-driven factory (`rag/retriever.py`).
Ship `v8_corrective_hyde`:
* a LangGraph subgraph `retrieve → grade → requery(once) → grade`;
* a deterministic grader (dense cosine + lexical support, thresholds calibrated on dev) instead
  of a cross-encoder, so the subgraph is fast on CPU and needs no second model;
* HyDE proposes candidates for weak requirements, but grading stays against the requirement
  (grading against the hypothetical raised false claims on irrelevant jobs from 0.19 to 0.82);
* requirements left at `none` are refused: no evidence ids, listed as missing for the writer.

**Evidence** (`evals/results/rag_eval.json`, 20 jobs with gold evidence): Recall@5 0.850
against 0.867 for the best variant (hybrid per requirement) and 0.750 for V0. The claim rate on
jobs with no relevant evidence is 0.191, against 0.294 for the expanded-query V8.

**Consequences.** One gold item of recall is traded for refusal behaviour. The HyDE text comes
from the fake LLM's glossary template, which is an optimistic proxy that has to be re-measured
with an open model. The selection rule was written after seeing dev numbers, so the test split
should be reported separately.

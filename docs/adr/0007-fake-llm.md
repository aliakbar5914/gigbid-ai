# ADR 0007: Deterministic fake LLM, zero paid calls

**Status:** accepted. **Shared pattern with v1.**

All LLM calls go through `agent/llm.py`. The default backend `fake` (`agent/fake_llm.py`)
returns schema-valid outputs computed from the same inputs the prompt would get, including a
deterministic HyDE hypothetical (glossary template) and a client brief. The scaffold makes no
paid calls. The `open` backend (OpenAI-compatible endpoint for Ollama, vLLM or a hosted
open-model provider) is wired with a cache, a hard call cap and a ledger, but has not been
exercised. Quality numbers produced on the fake backend are smoke tests, not results.

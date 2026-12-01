# ADR 0006: Signature extension X4, client research

**Status:** scaffold. **Differs from v1** (X2 A/B experiments).

**Decision.** A `client_research` node calls four marketplace tools (profile, spend, reviews,
past jobs) and produces a typed `ClientBrief` (spend tier, red flags, review themes, talking
points, and the tools each fact came from). It uses official marketplace APIs only: no
scraping, no web search, no attempt to identify the person behind the account. The supervisor
runs it before the decision when risk is borderline, or after a bid decision so the writer can
use a talking point. Reviews are wrapped as untrusted text.

**Planned.** Public company information through an official search API, and an eval that
compares GigSim reply rates with and without the talking point. See `docs/EXTENSION.md`.

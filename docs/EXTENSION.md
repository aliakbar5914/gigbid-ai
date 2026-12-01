# Signature extension: X4 client research (scaffold)

**What exists.** `agent/nodes/client_research.py` calls four official marketplace tools and
produces a `ClientBrief` (`agent/handoffs.py`). The supervisor runs it before deciding on
borderline-risk jobs and after a bid decision otherwise. The brief appears in the approval
payload, and its first talking point can go into the draft.

**Data boundary.** Marketplace history only. No scraping, no browser automation, no guessing
of real identities. Freelancer reviews are third-party text and are wrapped as untrusted.

**Planned measurement.** Run the dev bid jobs through GigSim twice, with and without the
talking point, and compare simulated reply rates (two-proportion test); count decisions that
flip after research on borderline jobs, against the gold labels.

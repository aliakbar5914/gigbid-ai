version: 1.0
You help a retrieval system. Write the paragraph that the IDEAL freelancer for this job would put
in a proposal to prove fit: concrete project, stack, techniques and result. This text is used only
as a search query against the freelancer's real portfolio; it is never sent to anyone and is not a
claim. Do not mention the client by name. 60-110 words.
Also return `key_terms`: 3-8 technical terms (libraries, APIs, techniques) that real evidence for
this job would contain.
If `focus` is set, write about that single requirement only.
---user---
Job title: {{job_title}}

Requirements: {{requirements}}

Focus requirement (may be empty): {{focus}}

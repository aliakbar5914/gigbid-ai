# Tools (v2, fine-grained)

| Tool | Server | R/W | Annotations | Used by |
|---|---|---|---|---|
| search_jobs, get_job | marketplace | R | readOnly, idempotent | scout |
| get_job_budget, get_connects_cost, get_connects_balance | marketplace | R | readOnly, idempotent | pricing |
| get_client_profile, get_client_spend | marketplace | R | readOnly, idempotent | risk_assessor, client_research |
| get_client_reviews, get_client_job_history | marketplace | R | readOnly, idempotent | client_research |
| list_messages | marketplace | R | readOnly | client_liaison |
| preview_proposal | marketplace | R | readOnly (dry run, stores nothing) | UI / hosts |
| create_proposal_draft | marketplace | W | not destructive, idempotent; idempotency_key + dry_run | approval_gate |
| submit_proposal | marketplace | W | destructive, idempotent; idempotency_key + dry_run | submitter (after approval only) |
| send_message | marketplace | W | destructive, idempotent; idempotency_key + dry_run | liaison_sender (after approval only) |
| sim_advance | marketplace | W | GigSim eval only | evaluator |
| search_evidence | portfolio | R | readOnly | hosts |
| search_case_studies, search_repos, search_reviews, search_past_proposals | portfolio | R | readOnly | fit_matcher (reviews), writer, hosts |
| grade_requirement | portfolio | R | readOnly (V8 + HyDE for one requirement) | fit_matcher |
| get_case_study, get_repo, list_skills | portfolio | R | readOnly | writer, critic, hosts |
| free_slots, create_interview_hold, create_email_draft | workspace | R/W | as declared | client_liaison |

Auth: the marketplace HTTP mode (`python -m mcp_servers.marketplace.server --http`) requires
`Authorization: Bearer $MARKETPLACE_MCP_TOKEN`. Every marketplace call is appended to the audit
log with the trace id and PII masked. Schemas are frozen in `tests/contract/snapshots/`.
Third-party servers (official Upwork MCP, GitHub MCP) are planned, not connected.

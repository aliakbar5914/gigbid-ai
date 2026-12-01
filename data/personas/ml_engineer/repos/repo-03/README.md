# llm-serving-gateway (synthetic sample repo)

Thin gateway used in the clinical-summary deployment. It checks the tenant's API key, applies a
token-bucket rate limit per tenant, forwards OpenAI-compatible requests to the vLLM server with a
timeout and one retry, and logs only metadata (never the note text).

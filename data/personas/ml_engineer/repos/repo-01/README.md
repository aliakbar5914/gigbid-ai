# rag-support-bot (synthetic sample repo)

Retrieval layer of the help-desk assistant. Combines Postgres full-text search with pgvector
cosine search, merges the two lists with reciprocal rank fusion, reranks the top 30 with a
cross-encoder and refuses to answer when the best score is below a threshold. A FastAPI route
returns the answer together with the cited article ids.

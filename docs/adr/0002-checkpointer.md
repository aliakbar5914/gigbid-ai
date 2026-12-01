# ADR 0002: SQLite checkpointer and store

**Status:** accepted. **Shared with v1.**

LangGraph `AsyncSqliteSaver` (`langgraph-checkpoint-sqlite`) holds per-thread checkpoints and
the LangGraph `SqliteStore` holds long-term memory. Both are single files under
`data/processed/` (overridable via `GIGBID_CHECKPOINTS` / `GIGBID_STORE`, which tests point at a
temp dir). This is enough to show crash-and-resume across OS processes. The assignment's
Postgres checkpointer is a drop-in swap (`langgraph-checkpoint-postgres`) when the deployment
exists.

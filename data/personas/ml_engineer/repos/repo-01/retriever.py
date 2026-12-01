# app/retriever.py  (synthetic sample code)
from dataclasses import dataclass

import psycopg
from sentence_transformers import CrossEncoder

from app.embeddings import embed

RERANKER = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
MIN_SCORE = 0.35

HYBRID_SQL = """
with dense as (
  select id, row_number() over (order by embedding <=> %(qvec)s) as r
  from chunks order by embedding <=> %(qvec)s limit 50),
sparse as (
  select id, row_number() over (order by ts_rank(tsv, q) desc) as r
  from chunks, plainto_tsquery('english', %(q)s) q where tsv @@ q limit 50)
select c.id, c.article_id, c.text,
       coalesce(1.0 / (60 + d.r), 0) + coalesce(1.0 / (60 + s.r), 0) as rrf
from chunks c left join dense d using (id) left join sparse s using (id)
where d.id is not null or s.id is not null
order by rrf desc limit 30
"""


@dataclass
class Hit:
    chunk_id: int
    article_id: int
    text: str
    score: float


def retrieve(conn: psycopg.Connection, question: str, k: int = 5) -> list[Hit]:
    rows = conn.execute(HYBRID_SQL, {"q": question, "qvec": embed(question)}).fetchall()
    scores = RERANKER.predict([(question, r[2]) for r in rows]) if rows else []
    hits = sorted((Hit(r[0], r[1], r[2], float(s)) for r, s in zip(rows, scores)),
                  key=lambda h: h.score, reverse=True)[:k]
    # refuse instead of guessing when nothing relevant was found
    return hits if hits and hits[0].score >= MIN_SCORE else []

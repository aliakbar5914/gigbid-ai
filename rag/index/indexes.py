"""Chunk-level dense (fastembed, open BAAI/bge-small-en-v1.5 on CPU) + BM25 index over one
persona's evidence, plus an optional open cross-encoder reranker (V3).

Vector store: a flat, on-disk index (numpy) per persona. The corpora are ~100-200 chunks, so
an exact dot product is faster than a round trip to a vector server (docs/adr/0008).

Incremental re-indexing (B1): embeddings are cached PER CHUNK, keyed by a hash of the embedding
model + chunk text (data/processed/index/<persona>-emb.npz). When the user adds work in the UI,
`reindex(persona)` rebuilds BM25 (cheap) and embeds only chunks whose text is new."""
from __future__ import annotations

import functools
import hashlib
import re

import numpy as np
from rank_bm25 import BM25Okapi

from agent.config import ROOT, cfg
from rag.ingest.loaders import chunk, load_items

CACHE = ROOT / "data/processed/index"
STOP = set("a an and the of to for in on with by our we you your is are be as at or from this "
           "that it will need needs needed looking someone who can have has must should "
           "experience experienced developer project work using use build create help also "
           "able good strong new".split())


def tokenize(text: str) -> list[str]:
    # keep library names like "next.js", "node.js", "c#" intact
    return re.findall(r"[a-z0-9][a-z0-9.+#_/-]*[a-z0-9+#]|[a-z0-9]", text.lower())


def content_terms(text: str) -> set[str]:
    return {t for t in tokenize(text) if t not in STOP and len(t) > 2}


@functools.lru_cache
def embedder():
    from fastembed import TextEmbedding
    return TextEmbedding(cfg("models", "embeddings"))


def embed(texts: list[str]) -> np.ndarray:
    v = np.array(list(embedder().embed(texts)), dtype=np.float32)
    return v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-9)


@functools.lru_cache(maxsize=4096)
def embed_query(query: str) -> np.ndarray:
    """Queries repeat a lot (the same requirement is graded, re-queried and searched by several
    variants), so single-query embeddings are memoised per process."""
    return embed([query])[0]


class Index:
    def __init__(self, persona: str):
        self.persona = persona
        self.items = {i["id"]: i for i in load_items(persona)}
        self.chunks = [c for it in self.items.values() for c in chunk(it)]
        self.texts = [f"{self.items[c['item_id']]['title']}. {c['text']}" for c in self.chunks]
        self.terms = [content_terms(t) for t in self.texts]
        self.vecs, self.embedded_new = _cached_embeddings(persona, self.texts)
        self.bm25 = BM25Okapi([tokenize(t) for t in self.texts]) if self.texts else None

    def similarities(self, query: str) -> np.ndarray:
        return self.vecs @ embed_query(query) if len(self.chunks) else np.zeros(0)

    def dense(self, query: str, k: int = 20) -> list[tuple[int, float]]:
        s = self.similarities(query)
        return [(int(i), float(s[i])) for i in np.argsort(-s)[:k]]

    def sparse(self, query: str, k: int = 20) -> list[tuple[int, float]]:
        if self.bm25 is None:
            return []
        s = self.bm25.get_scores(tokenize(query))
        return [(int(i), float(s[i])) for i in np.argsort(-s)[:k] if s[i] > 0]


def _chunk_key(text: str) -> str:
    return hashlib.sha256((cfg("models", "embeddings") + "|" + text).encode()).hexdigest()[:24]


def _cached_embeddings(persona: str, texts: list[str]) -> tuple[np.ndarray, int]:
    """Return (vectors, number of chunks that had to be embedded now)."""
    path = CACHE / f"{persona}-emb.npz"
    cache: dict[str, np.ndarray] = {}
    if path.exists():
        z = np.load(path)
        cache = dict(zip(z["keys"].tolist(), z["vecs"], strict=True))
    keys = [_chunk_key(t) for t in texts]
    missing = [i for i, k in enumerate(keys) if k not in cache]
    if missing:
        for i, v in zip(missing, embed([texts[i] for i in missing]), strict=True):
            cache[keys[i]] = v
        CACHE.mkdir(parents=True, exist_ok=True)
        live = {k: cache[k] for k in keys}  # drop vectors of deleted chunks
        np.savez(path, keys=np.array(list(live)), vecs=np.array(list(live.values())))
    if not texts:
        return np.zeros((0, 384), np.float32), 0
    return np.array([cache[k] for k in keys], dtype=np.float32), len(missing)


@functools.lru_cache
def _index(persona: str) -> Index:
    return Index(persona)


def get_index(persona: str | None = None) -> Index:
    return _index(persona or cfg("persona"))


def reindex(persona: str) -> dict:
    """Called after the user adds or deletes portfolio work. Returns what changed."""
    _index.cache_clear()
    idx = get_index(persona)
    return {"persona": persona, "items": len(idx.items), "chunks": len(idx.chunks),
            "embedded_new_chunks": idx.embedded_new}


@functools.lru_cache
def reranker():
    """Open cross-encoder for V3 (CPU, ONNX). Model name in config (models.reranker)."""
    from fastembed.rerank.cross_encoder import TextCrossEncoder
    return TextCrossEncoder(cfg("models", "reranker", default="Xenova/ms-marco-MiniLM-L-12-v2"))


def rerank(query: str, texts: list[str]) -> list[float]:
    return [float(s) for s in reranker().rerank(query, texts)] if texts else []

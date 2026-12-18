"""Hybrid retriever: dense + BM25 sparse, combined with alpha, then rerank.

This mirrors a Pinecone hybrid index using the dotproduct metric: each chunk
has a dense vector and a BM25 sparse vector, and ``alpha`` balances them
(alpha=1 is dense-only, alpha=0 is sparse-only). The local implementation
normalizes each score list before combining so alpha is meaningful; the
optional Pinecone adapter in store.py uses the same alpha convention.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.config import settings
from app.retrieval.bm25 import BM25Index
from app.retrieval.chunking import Chunk, load_chunks
from app.retrieval.embeddings import HashingEmbedder
from app.retrieval.reranker import rerank


@dataclass
class SearchResult:
    chunk: Chunk
    score: float
    dense_score: float
    sparse_score: float


def _normalize(scores: list[float]) -> list[float]:
    lo, hi = min(scores), max(scores)
    if hi == lo:
        return [0.0] * len(scores)
    return [(s - lo) / (hi - lo) for s in scores]


class HybridRetriever:
    def __init__(self, chunks: list[Chunk], alpha: float | None = None,
                 candidates_before_rerank: int | None = None):
        self.chunks = chunks
        self.alpha = settings.hybrid_alpha if alpha is None else alpha
        self.candidates = (
            settings.candidates_before_rerank
            if candidates_before_rerank is None
            else candidates_before_rerank
        )
        self.bm25 = BM25Index([c.searchable_text for c in chunks])
        self.embedder = HashingEmbedder()
        self.dense_vectors = [self.embedder.embed(c.searchable_text) for c in chunks]

    @classmethod
    def from_docs(cls, docs_dir: Path | None = None, **kwargs) -> "HybridRetriever":
        return cls(load_chunks(docs_dir or settings.docs_dir), **kwargs)

    def _scored(self, query: str, alpha: float) -> list[SearchResult]:
        query_vector = self.embedder.embed(query)
        dense_raw = [self.embedder.cosine(query_vector, v) for v in self.dense_vectors]
        sparse_raw = self.bm25.scores(query)
        dense, sparse = _normalize(dense_raw), _normalize(sparse_raw)
        results = [
            SearchResult(
                chunk=chunk,
                score=alpha * d + (1 - alpha) * s,
                dense_score=d,
                sparse_score=s,
            )
            for chunk, d, s in zip(self.chunks, dense, sparse)
        ]
        results.sort(key=lambda r: r.score, reverse=True)
        return results

    def search(self, query: str, top_k: int = 5, mode: str = "hybrid+rerank") -> list[SearchResult]:
        """mode: 'dense' | 'hybrid' | 'hybrid+rerank'"""
        if mode == "dense":
            return self._scored(query, alpha=1.0)[:top_k]
        if mode == "hybrid":
            return self._scored(query, alpha=self.alpha)[:top_k]
        if mode == "hybrid+rerank":
            candidates = self._scored(query, alpha=self.alpha)[: self.candidates]
            by_id = {r.chunk.id: r for r in candidates}
            reranked = rerank(query, [(r.chunk, r.score) for r in candidates], top_k)
            return [
                SearchResult(chunk=chunk, score=score,
                             dense_score=by_id[chunk.id].dense_score,
                             sparse_score=by_id[chunk.id].sparse_score)
                for chunk, score in reranked
            ]
        raise ValueError(f"unknown search mode: {mode}")

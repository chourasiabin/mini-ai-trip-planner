"""A small deterministic reranker (cross-encoder stand-in).

A production system would use a cross-encoder model here. This version scores
query/chunk pairs with exact-phrase, title, and term-coverage features, which
is enough to demonstrate (and measure) why reranking a larger candidate set
pushes the correct section higher, at some latency cost.
"""
from __future__ import annotations

from app.retrieval.bm25 import tokenize
from app.retrieval.chunking import Chunk


def rerank_score(query: str, chunk: Chunk, base_score: float) -> float:
    query_terms = set(tokenize(query))
    if not query_terms:
        return base_score
    title_terms = set(tokenize(chunk.title))
    section_terms = set(tokenize(chunk.section))
    text_terms = set(tokenize(chunk.text))
    coverage = len(query_terms & text_terms) / len(query_terms)
    title_hit = len(query_terms & title_terms) / len(query_terms)
    section_hit = len(query_terms & section_terms) / len(query_terms)
    phrase_bonus = 0.5 if query.strip().lower() in chunk.text.lower() else 0.0
    return base_score + 1.2 * coverage + 1.0 * title_hit + 0.8 * section_hit + phrase_bonus


def rerank(query: str, scored: list[tuple[Chunk, float]], top_k: int) -> list[tuple[Chunk, float]]:
    reranked = [(chunk, rerank_score(query, chunk, score)) for chunk, score in scored]
    reranked.sort(key=lambda pair: pair[1], reverse=True)
    return reranked[:top_k]

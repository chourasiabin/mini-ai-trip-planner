"""BM25 sparse retrieval, implemented by hand (Week 1 exercise).

BM25 rewards exact and rare terms (hotel names, "resort fee", airport codes)
that dense embeddings can blur. Three ingredients:
- term frequency: how often a query term appears in a chunk (with saturation),
- inverse document frequency: rare terms count more than common words,
- length normalization: long chunks do not win just for containing more words.
"""
from __future__ import annotations

import math
import re
from collections import Counter

STOPWORDS = {
    "a", "an", "the", "is", "are", "do", "does", "what", "when", "where",
    "how", "much", "many", "i", "me", "my", "to", "of", "in", "on", "at",
    "for", "and", "or", "can", "which", "with", "from", "it", "this",
}


def tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS]


class BM25Index:
    def __init__(self, documents: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.doc_tokens = [tokenize(d) for d in documents]
        self.doc_freqs = [Counter(tokens) for tokens in self.doc_tokens]
        self.avg_len = sum(len(t) for t in self.doc_tokens) / max(len(self.doc_tokens), 1)
        n = len(documents)
        df: Counter[str] = Counter()
        for tokens in self.doc_tokens:
            df.update(set(tokens))
        self.idf = {
            term: math.log(1 + (n - count + 0.5) / (count + 0.5)) for term, count in df.items()
        }

    def sparse_vector(self, text: str) -> dict[str, float]:
        """BM25-weighted sparse representation (what a hybrid index stores)."""
        counts = Counter(tokenize(text))
        return {term: self._term_weight(term, counts, len(tokenize(text))) for term in counts}

    def _term_weight(self, term: str, counts: Counter, doc_len: int) -> float:
        tf = counts.get(term, 0)
        if tf == 0:
            return 0.0
        norm = 1 - self.b + self.b * (doc_len / self.avg_len if self.avg_len else 1)
        return self.idf.get(term, 0.0) * (tf * (self.k1 + 1)) / (tf + self.k1 * norm)

    def scores(self, query: str) -> list[float]:
        query_terms = tokenize(query)
        result = []
        for counts, tokens in zip(self.doc_freqs, self.doc_tokens):
            result.append(sum(self._term_weight(t, counts, len(tokens)) for t in query_terms))
        return result

"""Local dense embeddings (offline stand-in for Titan Text Embeddings).

A hashing embedder over tokens, character n-grams (so typos still match),
and a small synonym map (so "extra nightly charge" can match "resort fee").
It is deliberately simple and deterministic: the point of this practice
project is measuring dense vs hybrid vs rerank, not embedding quality.
When Bedrock is configured, app.llm documents how Titan embeddings would
replace this class behind the same interface.
"""
from __future__ import annotations

import hashlib
import math

from app.retrieval.bm25 import tokenize

SYNONYMS: dict[str, list[str]] = {
    "charge": ["fee", "cost"],
    "extra": ["fee"],
    "price": ["cost", "fee"],
    "refund": ["cancellation", "cancel"],
    "cancel": ["cancellation"],
    "breakfast": ["food"],
    "eat": ["food", "restaurant"],
    "food": ["restaurant"],
    "walk": ["walking"],
    "stroll": ["walking"],
    "sleep": ["hotel", "room"],
    "stay": ["hotel"],
    "bag": ["baggage"],
    "luggage": ["baggage"],
    "plane": ["flight"],
    "fly": ["flight"],
    "kids": ["family"],
    "children": ["family"],
    "quiet": ["garden"],
    "cheap": ["budget"],
    "pool": ["swim"],
    "swim": ["pool"],
}


class HashingEmbedder:
    def __init__(self, dimensions: int = 512):
        self.dimensions = dimensions

    def _features(self, text: str) -> list[tuple[str, float]]:
        features: list[tuple[str, float]] = []
        for token in tokenize(text):
            features.append((f"tok:{token}", 1.0))
            for synonym in SYNONYMS.get(token, []):
                features.append((f"tok:{synonym}", 0.6))
            padded = f"#{token}#"
            for i in range(len(padded) - 2):
                features.append((f"tri:{padded[i:i + 3]}", 0.35))
        return features

    def embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        for feature, weight in self._features(text):
            digest = hashlib.md5(feature.encode()).digest()
            index = int.from_bytes(digest[:4], "little") % self.dimensions
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[index] += sign * weight
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]

    @staticmethod
    def cosine(a: list[float], b: list[float]) -> float:
        return sum(x * y for x, y in zip(a, b))  # vectors are unit-normalized

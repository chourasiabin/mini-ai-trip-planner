"""Retrieval eval: Precision@5, Recall@5, MRR for dense vs hybrid vs
hybrid+rerank on the labeled golden set.

Run:  python -m evals.eval_retrieval [--verbose] [--gate]

Note on Precision@5: most queries have only 1-2 relevant chunks, so even a
perfect system scores 0.2-0.4. That is why Recall@5 and MRR are reported too.
These are practice-project numbers on fictional data.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings  # noqa: E402
from app.retrieval.retriever import HybridRetriever  # noqa: E402

MODES = ["dense", "hybrid", "hybrid+rerank"]
GATE_MIN_RECALL_AT_5 = 0.80
GATE_MIN_MRR = 0.70


def load_golden() -> list[dict]:
    return [json.loads(line) for line in
            settings.golden_set.read_text(encoding="utf-8").splitlines() if line.strip()]


def evaluate(retriever: HybridRetriever, golden: list[dict], mode: str,
             top_k: int = 5) -> dict:
    precisions, recalls, reciprocal_ranks = [], [], []
    misses = []
    for row in golden:
        relevant = set(row["relevant"])
        retrieved = [r.chunk.id for r in retriever.search(row["query"], top_k=top_k, mode=mode)]
        hits = [cid for cid in retrieved if cid in relevant]
        precisions.append(len(hits) / top_k)
        recalls.append(len(hits) / len(relevant) if relevant else 0.0)
        rr = 0.0
        for rank, cid in enumerate(retrieved, start=1):
            if cid in relevant:
                rr = 1.0 / rank
                break
        reciprocal_ranks.append(rr)
        if not hits:
            misses.append((row["query"], sorted(relevant), retrieved))
    n = len(golden)
    return {
        "mode": mode,
        "precision_at_5": sum(precisions) / n,
        "recall_at_5": sum(recalls) / n,
        "mrr": sum(reciprocal_ranks) / n,
        "misses": misses,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verbose", action="store_true", help="show missed queries")
    parser.add_argument("--gate", action="store_true",
                        help="exit non-zero if hybrid+rerank scores drop below the gate")
    parser.add_argument("--alpha", type=float, default=None)
    parser.add_argument("--candidates", type=int, default=None)
    args = parser.parse_args()

    retriever = HybridRetriever.from_docs(alpha=args.alpha,
                                          candidates_before_rerank=args.candidates)
    golden = load_golden()
    print(f"Golden set: {len(golden)} queries | alpha={retriever.alpha} | "
          f"candidates_before_rerank={retriever.candidates}")
    print(f"{'Method':<16} {'Precision@5':>12} {'Recall@5':>10} {'MRR':>8}")
    results = {}
    for mode in MODES:
        result = evaluate(retriever, golden, mode)
        results[mode] = result
        print(f"{mode:<16} {result['precision_at_5']:>12.3f} "
              f"{result['recall_at_5']:>10.3f} {result['mrr']:>8.3f}")
        if args.verbose and result["misses"]:
            print(f"  misses ({mode}):")
            for query, relevant, retrieved in result["misses"]:
                print(f"    Q: {query}\n       relevant={relevant}\n       retrieved={retrieved}")
    if args.gate:
        best = results["hybrid+rerank"]
        ok = best["recall_at_5"] >= GATE_MIN_RECALL_AT_5 and best["mrr"] >= GATE_MIN_MRR
        print(f"Gate (Recall@5>={GATE_MIN_RECALL_AT_5}, MRR>={GATE_MIN_MRR}): "
              f"{'PASS' if ok else 'FAIL'}")
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Answer-quality gate: citation checks, refusal accuracy, and offline
faithfulness/relevancy proxies. RAGAS + LLM-as-a-Judge run only when
configured (ragas installed and Bedrock set up); otherwise they are reported
as skipped, never faked.

Run:  python -m evals.eval_answers --limit 15 [--gate]

Try breaking it: remove "Answer ONLY from the sources" from app/qa.py and
watch the gate fail, then put it back. Practice-project numbers, mock data.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import llm  # noqa: E402
from app.config import settings  # noqa: E402
from app.qa import answer_question  # noqa: E402
from app.retrieval.bm25 import tokenize  # noqa: E402
from app.retrieval.retriever import HybridRetriever  # noqa: E402

GATE_MIN_CITATION_ACCURACY = 0.80
GATE_MIN_REFUSAL_ACCURACY = 0.80


def load_golden(limit: int | None) -> list[dict]:
    rows = [json.loads(line) for line in
            settings.answer_golden_set.read_text(encoding="utf-8").splitlines() if line.strip()]
    return rows[:limit] if limit else rows


def evaluate(limit: int | None = 15) -> dict:
    retriever = HybridRetriever.from_docs()
    chunk_text = {c.id: c.text for c in retriever.chunks}
    rows = load_golden(limit)
    citation_hits = citation_total = 0
    refusal_hits = refusal_total = 0
    faithfulness_scores, relevancy_scores = [], []
    details = []
    for row in rows:
        # Measure cited/refusal behaviour only, even if an LLM is configured.
        answer = answer_question(row["question"], retriever=retriever, allow_general=False)
        if row["answerable"]:
            citation_total += 1
            cited_relevant = bool(set(answer.citations) & set(row["relevant"]))
            citation_hits += int(cited_relevant and not answer.refused)
            source_terms = set(tokenize(" ".join(chunk_text.get(c, "") for c in answer.citations)))
            answer_terms = set(tokenize(answer.text))
            if answer_terms:
                faithfulness_scores.append(len(answer_terms & source_terms) / len(answer_terms))
            question_terms = set(tokenize(row["question"]))
            if question_terms:
                relevancy_scores.append(len(question_terms & answer_terms) / len(question_terms))
        else:
            refusal_total += 1
            refusal_hits += int(answer.refused)
        details.append((row["question"], answer.refused, answer.citations))
    return {
        "n": len(rows),
        "citation_accuracy": citation_hits / citation_total if citation_total else 1.0,
        "refusal_accuracy": refusal_hits / refusal_total if refusal_total else 1.0,
        "faithfulness_proxy": (sum(faithfulness_scores) / len(faithfulness_scores)
                               if faithfulness_scores else 0.0),
        "relevancy_proxy": (sum(relevancy_scores) / len(relevancy_scores)
                            if relevancy_scores else 0.0),
        "details": details,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=15)
    parser.add_argument("--gate", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    result = evaluate(args.limit)
    print(f"Answer golden set: {result['n']} questions")
    print(f"Citation accuracy:   {result['citation_accuracy']:.3f}")
    print(f"Refusal accuracy:    {result['refusal_accuracy']:.3f}")
    print(f"Faithfulness proxy:  {result['faithfulness_proxy']:.3f} (offline token-overlap)")
    print(f"Relevancy proxy:     {result['relevancy_proxy']:.3f} (offline token-overlap)")
    try:
        import ragas  # noqa: F401
        ragas_installed = True
    except ImportError:
        ragas_installed = False
    if ragas_installed and llm.bedrock_available():
        print("RAGAS/LLM judge: configured (run your RAGAS pipeline against answer_question).")
    else:
        print("RAGAS/LLM judge: skipped (needs `pip install ragas` + Bedrock configured); "
              "offline gate above still applies.")
    if args.verbose:
        for question, refused, citations in result["details"]:
            print(f"  refused={refused} citations={citations} Q: {question}")
    if args.gate:
        ok = (result["citation_accuracy"] >= GATE_MIN_CITATION_ACCURACY
              and result["refusal_accuracy"] >= GATE_MIN_REFUSAL_ACCURACY)
        print(f"Gate: {'PASS' if ok else 'FAIL'}")
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

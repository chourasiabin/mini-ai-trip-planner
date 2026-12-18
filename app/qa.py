"""Q&A with two clearly separated modes.

Travel/policy questions answer ONLY from retrieved sources, with citations;
if retrieval confidence is low they are never guessed at. Questions the
documents cannot answer fall back to a configured general-knowledge LLM
(Gemini/Groq/Bedrock, see app/llm.py), labelled as general knowledge with
no citations. With no LLM configured, the fallback is an honest refusal.
Evals pass allow_general=False to measure the cited/refusal behaviour alone.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app import llm
from app.guardrails import check_input
from app.retrieval.bm25 import tokenize
from app.retrieval.retriever import HybridRetriever

REFUSAL = "I don't have that information in the practice travel documents."
MIN_COVERAGE = 0.6  # fraction of question terms that must appear in sources


@dataclass
class Answer:
    text: str
    citations: list[str]
    refused: bool
    blocked: bool = False
    mode: str = "docs"  # docs (cited) | general (LLM) | refusal | blocked


def _coverage(question: str, texts: list[str]) -> float:
    terms = set(tokenize(question))
    if not terms:
        return 0.0
    source_terms = set(tokenize(" ".join(texts)))
    return len(terms & source_terms) / len(terms)


def _general_or_refusal(question: str, allow_general: bool) -> Answer:
    if allow_general:
        general = llm.generate_general(question)
        if general:
            return Answer(
                text=general + "\n\n(General knowledge via LLM — not from "
                               "the practice travel documents.)",
                citations=[], refused=False, mode="general")
    return Answer(text=REFUSAL, citations=[], refused=True, mode="refusal")


def answer_question(question: str, retriever: HybridRetriever | None = None,
                    top_k: int = 3, allow_general: bool = True) -> Answer:
    guard = check_input(question)
    if not guard.allowed:
        return Answer(text="I can't help with that request.", citations=[],
                      refused=True, blocked=True, mode="blocked")
    retriever = retriever or HybridRetriever.from_docs()
    results = retriever.search(guard.text, top_k=top_k, mode="hybrid+rerank")
    texts = [r.chunk.text for r in results]
    if not results or _coverage(guard.text, texts) < MIN_COVERAGE:
        return _general_or_refusal(guard.text, allow_general)

    citations = [r.chunk.id for r in results]
    sources_block = "\n".join(f"[{r.chunk.id}] {r.chunk.text}" for r in results)
    model_text = llm.generate(
        "Answer ONLY from the sources below. Cite source ids like [hotel-tagus-view#fees]. "
        f"If the sources do not answer the question, say: {REFUSAL}\n\n"
        f"Sources:\n{sources_block}\n\nQuestion: {guard.text}"
    )
    if model_text:
        return Answer(text=model_text, citations=citations, refused=REFUSAL in model_text)

    # Extractive fallback: pick the sentences that best match the question.
    question_terms = set(tokenize(guard.text))
    # Weight overlapping terms by IDF so rare terms ("breakfast") beat
    # common ones (the hotel name, which appears in every section).
    scored_sentences: list[tuple[float, str, str]] = []
    for rank, result in enumerate(results):
        for sentence in re.split(r"(?<=[.!?])\s+", result.chunk.text):
            overlap_terms = question_terms & set(tokenize(sentence))
            # IDF-weighted overlap, plus a bonus for higher-ranked chunks.
            score = sum(retriever.bm25.idf.get(term, 1.0) for term in overlap_terms)
            score += (len(results) - rank) * 0.75 if score else 0.0
            if score:
                scored_sentences.append((score, sentence.strip(), result.chunk.id))
    scored_sentences.sort(reverse=True)
    picked = scored_sentences[:2]
    if not picked:
        return _general_or_refusal(guard.text, allow_general)
    text = " ".join(f"{sentence} [{chunk_id}]" for _, sentence, chunk_id in picked)
    used = sorted({chunk_id for _, _, chunk_id in picked})
    return Answer(text=text, citations=used, refused=False)

from app.config import settings
from app.retrieval.bm25 import BM25Index, tokenize
from app.retrieval.chunking import load_chunks, split_with_overlap
from app.retrieval.retriever import HybridRetriever
from evals.eval_retrieval import evaluate, load_golden


def test_chunks_have_section_ids():
    chunks = load_chunks(settings.docs_dir)
    ids = {c.id for c in chunks}
    assert "hotel-casa-alfama#fees" in ids
    assert "hotel-tagus-view#cancellation" in ids
    assert len(chunks) >= 30


def test_split_with_overlap():
    text = " ".join(f"word{i}" for i in range(300))
    pieces = split_with_overlap(text, max_tokens=120, overlap=20)
    assert len(pieces) >= 3
    assert all(len(p.split()) <= 120 for p in pieces)


def test_bm25_rewards_rare_exact_terms():
    index = BM25Index(["the hotel has a pool", "tagus view resort fee is 15 euros"])
    scores = index.scores("Tagus View resort fee")
    assert scores[1] > scores[0]


def test_tokenize_drops_stopwords():
    assert tokenize("What is the resort fee?") == ["resort", "fee"]


def test_hybrid_finds_resort_fee_section():
    retriever = HybridRetriever.from_docs()
    results = retriever.search("Does Tagus View charge a resort fee?", mode="hybrid+rerank")
    assert results[0].chunk.id == "hotel-tagus-view#fees"


def test_dense_mode_runs():
    retriever = HybridRetriever.from_docs()
    results = retriever.search("extra nightly charge at the hotel", mode="dense")
    assert len(results) == 5


def test_golden_set_has_50_queries():
    assert len(load_golden()) == 50


def test_hybrid_rerank_meets_gate():
    retriever = HybridRetriever.from_docs()
    result = evaluate(retriever, load_golden(), "hybrid+rerank")
    assert result["recall_at_5"] >= 0.80
    assert result["mrr"] >= 0.70

"""Optional Pinecone hybrid-index adapter.

Disabled gracefully when PINECONE_API_KEY is unset (the default): the local
HybridRetriever is used instead and nothing here is imported by core code
paths. When configured, ``ingest`` upserts each chunk's dense vector, BM25
sparse vector, and metadata into an index that must use the dotproduct
metric (required for hybrid search).
"""
from __future__ import annotations

from app.config import settings
from app.retrieval.chunking import Chunk, load_chunks
from app.retrieval.retriever import HybridRetriever


class PineconeNotConfigured(RuntimeError):
    pass


class PineconeStore:
    def __init__(self, index_name: str | None = None):
        if not settings.pinecone_configured:
            raise PineconeNotConfigured(
                "PINECONE_API_KEY is not set; using the local hybrid retriever instead. "
                "Set it in .env and `pip install pinecone` to enable Pinecone."
            )
        try:
            from pinecone import Pinecone  # type: ignore
        except ImportError as exc:
            raise PineconeNotConfigured(
                "pinecone package not installed; run `pip install pinecone`."
            ) from exc
        self._index = Pinecone(api_key=settings.pinecone_api_key).Index(
            index_name or settings.pinecone_index_name
        )

    def ingest(self, chunks: list[Chunk]) -> int:
        retriever = HybridRetriever(chunks)
        records = []
        for chunk, dense in zip(chunks, retriever.dense_vectors):
            sparse = retriever.bm25.sparse_vector(chunk.searchable_text)
            terms = sorted(sparse)
            records.append(
                {
                    "id": chunk.id,
                    "values": dense,
                    # Pinecone sparse vectors are index/value pairs; a real
                    # deployment maps terms to stable integer indices via a
                    # shared vocabulary. Kept explicit here for learning.
                    "sparse_values": {
                        "indices": [abs(hash(t)) % 100_000 for t in terms],
                        "values": [sparse[t] for t in terms],
                    },
                    "metadata": {"doc_id": chunk.doc_id, "title": chunk.title,
                                 "section": chunk.section, "text": chunk.text},
                }
            )
        self._index.upsert(vectors=records)
        return len(records)


def ingest_if_configured() -> str:
    chunks = load_chunks(settings.docs_dir)
    if not settings.pinecone_configured:
        return (f"Pinecone not configured; {len(chunks)} chunks indexed locally only. "
                "Set PINECONE_API_KEY in .env to enable Pinecone ingest.")
    count = PineconeStore().ingest(chunks)
    return f"Upserted {count} chunks into Pinecone index '{settings.pinecone_index_name}'."

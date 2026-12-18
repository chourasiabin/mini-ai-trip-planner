"""Ingest travel docs into the hybrid index.

Local (default):  python -m scripts.ingest
With Pinecone configured in .env, chunks are also upserted to Pinecone.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings  # noqa: E402
from app.retrieval.chunking import load_chunks  # noqa: E402
from app.retrieval.store import ingest_if_configured  # noqa: E402


def main() -> int:
    chunks = load_chunks(settings.docs_dir)
    print(f"Loaded {len(chunks)} chunks from {settings.docs_dir}:")
    for chunk in chunks:
        print(f"  {chunk.id}")
    print(ingest_if_configured())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

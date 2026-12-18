"""Section-based chunking of the fictional travel documents.

Policies are split by section so a question about resort fees retrieves the
fees section, not a whole hotel document. Chunk IDs look like
``hotel-casa-alfama#fees``: document slug + section slug. Long sections are
split further with a token limit and overlap so an answer is not cut in half
at a chunk boundary.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Chunk:
    id: str
    doc_id: str
    title: str
    section: str
    text: str

    @property
    def searchable_text(self) -> str:
        return f"{self.title} {self.section} {self.text}"


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def split_with_overlap(text: str, max_tokens: int = 120, overlap: int = 20) -> list[str]:
    words = text.split()
    if len(words) <= max_tokens:
        return [text]
    pieces, start = [], 0
    while start < len(words):
        pieces.append(" ".join(words[start : start + max_tokens]))
        if start + max_tokens >= len(words):
            break
        start += max(max_tokens - overlap, 1)
    return pieces


def chunk_markdown(doc_id: str, content: str) -> list[Chunk]:
    title = doc_id.replace("-", " ").title()
    sections: list[tuple[str, list[str]]] = []
    current_name, current_lines = "overview", []
    for line in content.splitlines():
        if line.startswith("# "):
            title = re.sub(r"\(.*?\)", "", line[2:]).strip()
        elif line.startswith("## "):
            if current_lines:
                sections.append((current_name, current_lines))
            current_name, current_lines = line[3:].strip(), []
        elif line.strip():
            current_lines.append(line.strip())
    if current_lines:
        sections.append((current_name, current_lines))

    chunks: list[Chunk] = []
    for section_name, lines in sections:
        body = " ".join(lines)
        for i, piece in enumerate(split_with_overlap(body)):
            suffix = "" if i == 0 else f"-{i + 1}"
            chunks.append(
                Chunk(
                    id=f"{doc_id}#{_slug(section_name)}{suffix}",
                    doc_id=doc_id,
                    title=title,
                    section=section_name,
                    text=piece,
                )
            )
    return chunks


def load_chunks(docs_dir: Path) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(Path(docs_dir).glob("*.md")):
        chunks.extend(chunk_markdown(path.stem, path.read_text(encoding="utf-8")))
    return chunks

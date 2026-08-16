"""
rag/retriever.py
-------------------
Phase 3.5 -- Task 10 (RAG).

Loads the curated documents in rag/knowledge_base/*.md and splits them
into small, retrievable chunks (paragraph-based, with a soft max size so
one giant paragraph doesn't dominate a search result).
"""

from __future__ import annotations

from pathlib import Path

KNOWLEDGE_DIR = Path(__file__).resolve().parent / "knowledge_base"
MAX_CHUNK_CHARS = 900


def _split_into_chunks(text: str) -> list[str]:
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks: list[str] = []
    buffer = ""
    for p in paragraphs:
        if len(buffer) + len(p) + 2 <= MAX_CHUNK_CHARS:
            buffer = f"{buffer}\n\n{p}".strip()
        else:
            if buffer:
                chunks.append(buffer)
            buffer = p if len(p) <= MAX_CHUNK_CHARS else p[:MAX_CHUNK_CHARS]
    if buffer:
        chunks.append(buffer)
    return chunks


def load_documents() -> list[dict]:
    """Returns a list of {source, heading, text} chunks ready to embed.
    `source` is the filename (used for lightweight citation in answers)."""
    chunks: list[dict] = []
    if not KNOWLEDGE_DIR.exists():
        return chunks

    for path in sorted(KNOWLEDGE_DIR.glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        heading = raw.splitlines()[0].lstrip("# ").strip() if raw.strip() else path.stem
        for chunk_text in _split_into_chunks(raw):
            chunks.append({"source": path.stem.replace("_", " ").title(), "heading": heading, "text": chunk_text})
    return chunks

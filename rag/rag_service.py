"""
rag/rag_service.py
---------------------
Phase 3.5 -- Task 10 (RAG), public entry point.

Builds a small FAISS (or numpy-fallback) knowledge base once per server
process from rag/knowledge_base/*.md, and exposes search_knowledge_base()
for the chatbot's `search_hospital_knowledge` tool.

IMPORTANT: this module never touches patient, doctor or appointment
data. Structured hospital data always goes through services/*.py against
MySQL (see ai/tool_functions.py) -- RAG here is strictly for
unstructured reference documents (policies, FAQs, guidelines, manuals,
health education). Mixing the two would let a stale document copy
answer a question that should have come from a live database row.
"""

from __future__ import annotations

import logging

import streamlit as st

from rag.embedder import embed, is_available
from rag.retriever import load_documents
from rag.vector_store import VectorStore

logger = logging.getLogger(__name__)

EMBEDDING_DIM = 384  # all-MiniLM-L6-v2


@st.cache_resource(show_spinner=False)
def _build_index() -> "VectorStore | None":
    if not is_available():
        return None
    chunks = load_documents()
    if not chunks:
        return None
    vectors = embed([c["text"] for c in chunks])
    if vectors is None:
        return None
    store = VectorStore(EMBEDDING_DIM)
    store.add(vectors, chunks)
    logger.info("RAG knowledge base built: %d chunk(s) from %d file(s).", store.size, len(set(c["source"] for c in chunks)))
    return store


def search_knowledge_base(query: str, k: int = 3) -> str:
    """Returns a short, readable text block of the top-k matching
    document chunks, or a plain-English message if the knowledge base
    isn't available/configured. Used by the `search_hospital_knowledge`
    tool across all three chatbot roles."""
    if not query or not query.strip():
        return "Please provide a topic or question to search the hospital knowledge base for."

    store = _build_index()
    if store is None:
        return (
            "The hospital knowledge base isn't available right now (the optional RAG dependencies "
            "may not be installed). Answer from general medical knowledge instead, and suggest the "
            "patient confirm hospital-specific policies with staff."
        )

    query_vec = embed([query])
    if query_vec is None:
        return "The hospital knowledge base isn't available right now."

    results = store.search(query_vec[0], k=k)
    if not results:
        return f"No hospital documents matched '{query}'."

    blocks = []
    for r in results:
        blocks.append(f"[{r['source']} -- {r['heading']}]\n{r['text']}")
    return "\n\n".join(blocks)

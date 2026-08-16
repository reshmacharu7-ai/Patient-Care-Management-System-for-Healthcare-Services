"""
rag/embedder.py
------------------
Phase 3.5 -- Task 10 (RAG).

Thin, cached wrapper around a Sentence-Transformers embedding model.
This is used ONLY for the curated document knowledge base (hospital
policies, FAQs, treatment guidelines, doctor manuals, health-education
notes) -- never for patient records, which always come straight from
MySQL via services/*.py.

Model: all-MiniLM-L6-v2 (384-dim, fast, runs locally with no API key).
"""

from __future__ import annotations

import logging

import numpy as np
import streamlit as st

logger = logging.getLogger(__name__)

MODEL_NAME = "all-MiniLM-L6-v2"


@st.cache_resource(show_spinner=False)
def _get_model():
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        logger.warning("sentence-transformers is not installed; RAG knowledge search is disabled.")
        return None
    try:
        return SentenceTransformer(MODEL_NAME)
    except Exception as exc:  # pragma: no cover - surfaced as a graceful fallback
        logger.error("Could not load embedding model '%s': %s", MODEL_NAME, exc)
        return None


def is_available() -> bool:
    return _get_model() is not None


def embed(texts: list[str]) -> "np.ndarray | None":
    """Returns an (N, 384) float32, L2-normalized embedding matrix, or
    None if the embedding model couldn't be loaded (e.g. the optional
    dependency isn't installed) -- callers must handle that gracefully."""
    model = _get_model()
    if model is None or not texts:
        return None
    vectors = model.encode(texts, convert_to_numpy=True, show_progress_bar=False, normalize_embeddings=True)
    return vectors.astype("float32")

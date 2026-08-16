"""
rag/vector_store.py
----------------------
Phase 3.5 -- Task 10 (RAG).

A minimal FAISS wrapper: cosine-similarity search over L2-normalized
vectors (implemented as an inner-product index, which is exactly cosine
similarity once vectors are normalized -- see rag/embedder.py). This
holds ONLY the curated document knowledge base; it never mirrors
patient/doctor/appointment rows, which stay in MySQL and are read
through services/*.py.
"""

from __future__ import annotations

import logging

import numpy as np

logger = logging.getLogger(__name__)


class VectorStore:
    def __init__(self, dimension: int):
        self.dimension = dimension
        self._index = None
        self._chunks: list[dict] = []
        self._faiss = None

    def _ensure_index(self):
        if self._index is not None:
            return
        try:
            import faiss
        except ImportError:
            logger.warning("faiss is not installed; falling back to plain numpy cosine search.")
            self._faiss = False
            self._index = "numpy"
            self._matrix = np.zeros((0, self.dimension), dtype="float32")
            return
        self._faiss = faiss
        self._index = faiss.IndexFlatIP(self.dimension)

    def add(self, vectors: np.ndarray, chunks: list[dict]) -> None:
        self._ensure_index()
        if len(vectors) == 0:
            return
        self._chunks.extend(chunks)
        if self._faiss:
            self._index.add(vectors)
        else:
            self._matrix = np.vstack([self._matrix, vectors]) if self._matrix.size else vectors

    def search(self, query_vector: np.ndarray, k: int = 3) -> list[dict]:
        self._ensure_index()
        if not self._chunks:
            return []
        k = min(k, len(self._chunks))
        if self._faiss:
            scores, idx = self._index.search(query_vector.reshape(1, -1), k)
            pairs = zip(idx[0], scores[0])
        else:
            sims = self._matrix @ query_vector.reshape(-1)
            top = np.argsort(-sims)[:k]
            pairs = [(i, sims[i]) for i in top]

        results = []
        for i, score in pairs:
            if i < 0 or i >= len(self._chunks):
                continue
            chunk = dict(self._chunks[i])
            chunk["score"] = float(score)
            results.append(chunk)
        return results

    @property
    def size(self) -> int:
        return len(self._chunks)

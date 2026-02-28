"""FAISS vector store manager with async-safe lazy loading."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from omniquery.utils.logging import get_logger

log = get_logger(__name__)


class VectorStore:
    """Manages FAISS index loading and similarity search."""

    def __init__(self, index_path: str, embeddings: Any) -> None:
        self._index_path = Path(index_path)
        self._embeddings = embeddings
        self._store = None
        self._load_lock = asyncio.Lock()

    def _load_sync(self) -> None:
        """Synchronous FAISS load — called under lock."""
        if self._store is not None:
            return

        from langchain_community.vectorstores import FAISS

        if not self._index_path.exists():
            raise FileNotFoundError(f"FAISS index not found at {self._index_path}")

        log.info("loading_faiss_index", path=str(self._index_path))
        self._store = FAISS.load_local(
            str(self._index_path),
            self._embeddings,
            allow_dangerous_deserialization=True,
        )
        log.info("faiss_index_loaded")

    async def ensure_loaded(self) -> None:
        """Async-safe lazy load. Prevents concurrent duplicate loads."""
        if self._store is not None:
            return
        async with self._load_lock:
            # Double-check under lock
            if self._store is not None:
                return
            # FAISS load is CPU-bound; run in executor to not block event loop
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(None, self._load_sync)

    def search(
        self,
        query: str,
        k: int = 5,
        score_threshold: float | None = None,
    ) -> list[dict[str, Any]]:
        """Perform similarity search, returning docs with scores."""
        if self._store is None:
            raise RuntimeError("FAISS index not loaded. Call ensure_loaded() first.")

        results = self._store.similarity_search_with_score(query, k=k)

        docs = []
        for doc, score in results:
            if score_threshold is not None and score > score_threshold:
                continue  # FAISS L2 distance: lower = better
            docs.append(
                {
                    "content": doc.page_content,
                    "metadata": doc.metadata,
                    "score": round(float(score), 4),
                }
            )
        return docs

    def get_collection_summary(self) -> str:
        """Short summary of available document collections."""
        if self._store is None:
            # Fallback for when index isn't loaded yet (e.g. graph build)
            if self._index_path.exists():
                self._load_sync()
            else:
                return "No vector index loaded."

        try:
            all_docs = self._store.docstore._dict
            sources: dict[str, int] = {}
            for doc in all_docs.values():
                src = doc.metadata.get("source", "unknown")
                sources[src] = sources.get(src, 0) + 1
            parts = [f"- {src}: {count} chunks" for src, count in sources.items()]
            return "\n".join(parts) if parts else "Vector index loaded (no metadata)."
        except Exception:
            return "Vector index loaded."

    @property
    def is_loaded(self) -> bool:
        return self._store is not None

"""Vector retrieval tool: semantic search over FAISS index."""

from __future__ import annotations

from typing import Any

from omniquery.stores.vector_store import VectorStore
from omniquery.tools.base import ToolResult
from omniquery.utils.logging import get_logger

log = get_logger(__name__)


class VectorTool:
    """Retrieves relevant documents using semantic similarity search."""

    name = "vector_search"
    description = "Retrieves relevant documents using semantic similarity search"

    def __init__(
        self, vector_store: VectorStore, search_k: int = 5, score_threshold: float | None = None
    ) -> None:
        self._store = vector_store
        self._search_k = search_k
        self._score_threshold = score_threshold

    async def execute(self, query: str, context: dict[str, Any] | None = None) -> ToolResult:
        try:
            docs = self._store.search(
                query, k=self._search_k, score_threshold=self._score_threshold
            )
        except Exception as e:
            log.error("vector_search_failed", error=str(e))
            return ToolResult(
                success=False,
                data=None,
                evidence=f"Vector search failed: {e}",
                error="search_error",
            )

        if not docs:
            return ToolResult(
                success=True,
                data=[],
                evidence="No relevant documents found for this query.",
                metadata={"num_results": 0},
            )

        evidence = self._format_evidence(docs)
        return ToolResult(
            success=True,
            data=docs,
            evidence=evidence,
            metadata={"num_results": len(docs)},
        )

    @staticmethod
    def _format_evidence(docs: list[dict]) -> str:
        """Format retrieved documents as evidence text."""
        lines = [f"Retrieved {len(docs)} relevant documents:\n"]
        for i, doc in enumerate(docs, 1):
            title = doc["metadata"].get("title", "Untitled")
            source = doc["metadata"].get("source", "unknown")
            score = doc["score"]
            content = doc["content"][:500]  # Cap content length
            lines.append(f"[{i}] {title} (source: {source}, score: {score:.4f})")
            lines.append(f"    {content}")
            lines.append("")
        return "\n".join(lines)

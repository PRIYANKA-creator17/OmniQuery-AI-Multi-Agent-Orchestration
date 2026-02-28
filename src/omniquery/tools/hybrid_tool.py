"""Hybrid tool: combines SQL and vector retrieval results."""

from __future__ import annotations

import asyncio
from typing import Any

from omniquery.tools.base import ToolResult
from omniquery.tools.sql_tool import SQLTool
from omniquery.tools.vector_tool import VectorTool
from omniquery.utils.logging import get_logger

log = get_logger(__name__)


class HybridTool:
    """Orchestrates SQL + vector search in parallel and merges results."""

    name = "hybrid_search"
    description = "Combines SQL structured data with document retrieval for complex queries"

    def __init__(self, sql_tool: SQLTool, vector_tool: VectorTool) -> None:
        self._sql = sql_tool
        self._vector = vector_tool

    async def execute(self, query: str, context: dict[str, Any] | None = None) -> ToolResult:
        # Run both tools concurrently
        sql_result, vector_result = await asyncio.gather(
            self._sql.execute(query, context),
            self._vector.execute(query, context),
            return_exceptions=True,
        )

        # Handle exceptions
        if isinstance(sql_result, Exception):
            sql_result = ToolResult(
                success=False,
                data=None,
                evidence=f"SQL tool error: {sql_result}",
                error="exception",
            )
        if isinstance(vector_result, Exception):
            vector_result = ToolResult(
                success=False,
                data=None,
                evidence=f"Vector tool error: {vector_result}",
                error="exception",
            )

        # Merge evidence
        evidence_parts = ["=== Hybrid Search Results ===\n"]

        evidence_parts.append("--- Structured Data (SQL) ---")
        evidence_parts.append(sql_result.evidence)
        evidence_parts.append("")

        evidence_parts.append("--- Document Retrieval ---")
        evidence_parts.append(vector_result.evidence)

        combined_evidence = "\n".join(evidence_parts)

        return ToolResult(
            success=sql_result.success or vector_result.success,
            data={
                "sql": sql_result.data,
                "vector": vector_result.data,
            },
            evidence=combined_evidence,
            metadata={
                "sql_success": sql_result.success,
                "vector_success": vector_result.success,
                "sql_metadata": sql_result.metadata,
                "vector_metadata": vector_result.metadata,
            },
        )

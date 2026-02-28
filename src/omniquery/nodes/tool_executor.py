"""Tool executor node: dispatches to the current tool in the plan."""

from __future__ import annotations

from typing import Any

from omniquery.state import QueryState
from omniquery.tools.base import ToolRegistry
from omniquery.utils.logging import get_logger
from omniquery.utils.timing import timed

log = get_logger(__name__)


def create_tool_executor_node(registry: ToolRegistry):
    """Factory for tool executor node."""

    @timed
    async def tool_executor_node(state: QueryState) -> dict:
        tool_plan = state.get("tool_plan", [])
        idx = state.get("current_tool_index", 0)

        if idx >= len(tool_plan):
            log.warning("tool_executor_no_more_tools")
            return {"current_tool_index": idx}

        tool_name = tool_plan[idx]
        log.info("executing_tool", tool=tool_name, index=idx, total=len(tool_plan))

        tool = registry.get(tool_name)
        result = await tool.execute(state["query"])

        # Merge result into tool_results
        tool_results = dict(state.get("tool_results", {}))
        tool_results[tool_name] = {
            "success": result.success,
            "evidence": result.evidence,
            "data": result.data,
            "metadata": result.metadata,
            "error": result.error,
        }

        # Extract specific fields if available
        updates: dict[str, Any] = {
            "tool_results": tool_results,
            "current_tool_index": idx + 1,
        }

        if tool_name == "sql_query" and result.metadata:
            updates["sql_query"] = result.metadata.get("sql")
            if result.success:
                updates["sql_result"] = result.data

        if tool_name == "vector_search" and result.success:
            updates["retrieved_docs"] = result.data

        if tool_name == "hybrid_search" and result.success and isinstance(result.data, dict):
            updates["sql_result"] = result.data.get("sql")
            updates["retrieved_docs"] = result.data.get("vector")
            if result.metadata:
                updates["sql_query"] = result.metadata.get("sql_metadata", {}).get("sql")

        return updates

    return tool_executor_node

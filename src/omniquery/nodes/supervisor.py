"""Supervisor node: translates route into tool execution plan."""

from __future__ import annotations

from typing import Any

from omniquery.state import QueryState
from omniquery.utils.logging import get_logger
from omniquery.utils.timing import timed

log = get_logger(__name__)

# Deterministic mapping — the LLM already made the routing decision.
# The supervisor enforces it. No second LLM call needed for tool selection.
ROUTE_TO_TOOLS: dict[str, list[str]] = {
    "sql": ["sql_query"],
    "vector": ["vector_search"],
    "hybrid": ["hybrid_search"],
}


def create_supervisor_node(llm: Any, available_tools: list[str]):
    """Factory for supervisor node."""

    @timed
    async def supervisor_node(state: QueryState) -> dict:
        route = state.get("route", "hybrid")
        issues = state.get("quality_issues", [])

        # Deterministic tool plan based on route
        tool_plan = list(ROUTE_TO_TOOLS.get(route, ["hybrid_search"]))

        # On retry: if the current route's tool failed, try broadening
        if issues:
            prev_results = state.get("tool_results", {})
            all_failed = all(not r.get("success", False) for r in prev_results.values())
            if all_failed and route == "sql":
                # SQL failed — try hybrid to also get document context
                tool_plan = ["hybrid_search"]
                log.info("supervisor_retry_broadened", original=route, new_plan=tool_plan)
            elif all_failed and route == "vector":
                tool_plan = ["hybrid_search"]
                log.info("supervisor_retry_broadened", original=route, new_plan=tool_plan)

        # Validate tools exist in registry
        tool_plan = [t for t in tool_plan if t in available_tools]
        if not tool_plan:
            tool_plan = (
                ["hybrid_search"] if "hybrid_search" in available_tools else available_tools[:1]
            )

        log.info("tool_plan_created", plan=tool_plan, route=route)

        return {
            "tool_plan": tool_plan,
            "current_tool_index": 0,
            "tool_results": {},  # Clear previous results on new plan
        }

    return supervisor_node

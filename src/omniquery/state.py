"""LangGraph state schema for the OmniQuery pipeline."""

from __future__ import annotations

from typing import Any, Literal, TypedDict


class QueryState(TypedDict, total=False):
    # ---- Input ----
    query: str

    # ---- Router output ----
    route: Literal["sql", "vector", "hybrid"]
    route_confidence: float
    route_reasoning: str

    # ---- Supervisor plan ----
    tool_plan: list[str]
    current_tool_index: int

    # ---- Tool execution ----
    tool_results: dict[str, Any]
    sql_query: str | None
    sql_result: list[dict[str, Any]] | None
    retrieved_docs: list[dict[str, Any]] | None

    # ---- Answer generation ----
    draft_answer: str

    # ---- Reflection ----
    reflection_count: int
    max_reflections: int
    quality_score: float
    quality_issues: list[str]
    reflection_action: Literal["accept", "retry_tool", "retry_answer", "escalate"]

    # ---- Final ----
    final_answer: str
    metadata: dict[str, Any]

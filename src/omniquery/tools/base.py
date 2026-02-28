"""Tool interface protocol and standardized result type."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


@dataclass
class ToolResult:
    """Standardized tool output."""

    success: bool
    data: Any
    evidence: str  # Human-readable evidence for the LLM
    metadata: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


@runtime_checkable
class QueryTool(Protocol):
    """Interface all tools must satisfy."""

    @property
    def name(self) -> str: ...

    @property
    def description(self) -> str: ...

    async def execute(self, query: str, context: dict[str, Any] | None = None) -> ToolResult: ...


class ToolRegistry:
    """Maps tool names to instances."""

    def __init__(self) -> None:
        self._tools: dict[str, QueryTool] = {}

    def register(self, tool: QueryTool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> QueryTool:
        if name not in self._tools:
            raise KeyError(f"Tool '{name}' not registered. Available: {list(self._tools.keys())}")
        return self._tools[name]

    @property
    def available_tools(self) -> list[str]:
        return list(self._tools.keys())

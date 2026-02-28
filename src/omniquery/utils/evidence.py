"""Shared evidence compilation utilities."""

from __future__ import annotations

from typing import Any


def compile_evidence(tool_results: dict[str, Any]) -> str:
    """Merge all tool evidence into a single formatted string.

    Used by both the formatter and reflector nodes to avoid
    divergent evidence formatting.
    """
    parts = []
    for tool_name, result in tool_results.items():
        evidence = result.get("evidence", "No evidence available.")
        parts.append(f"[Tool: {tool_name}]\n{evidence}")
    return "\n\n".join(parts) if parts else "No evidence available."

"""Tests for the reflector node."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from omniquery.nodes.reflector import _parse_reflection, create_reflector_node


class TestParseReflection:
    def test_valid_json(self):
        text = '{"quality_score": 0.8, "issues": [], "action": "accept", "reason": "good"}'
        result = _parse_reflection(text)
        assert result["quality_score"] == 0.8
        assert result["action"] == "accept"

    def test_fallback_on_invalid(self):
        result = _parse_reflection("not json at all")
        assert result["action"] == "accept"
        assert result["quality_score"] == 0.5


@pytest.mark.asyncio
async def test_reflector_accept():
    llm = AsyncMock()
    llm.ainvoke.return_value = MagicMock(
        content='{"quality_score": 0.9, "issues": [], "action": "accept", "reason": "good answer"}'
    )

    reflector = create_reflector_node(llm)
    state = {
        "query": "test",
        "route": "sql",
        "tool_results": {"sql_query": {"evidence": "some data"}},
        "draft_answer": "The answer is 42.",
        "reflection_count": 0,
        "max_reflections": 2,
    }
    result = await reflector(state)

    assert result["reflection_action"] == "accept"
    assert result["final_answer"] == "The answer is 42."


@pytest.mark.asyncio
async def test_reflector_max_reached():
    llm = AsyncMock()

    reflector = create_reflector_node(llm)
    state = {
        "query": "test",
        "route": "sql",
        "tool_results": {},
        "draft_answer": "answer",
        "reflection_count": 2,
        "max_reflections": 2,
    }
    result = await reflector(state)

    assert result["reflection_action"] == "accept"
    llm.ainvoke.assert_not_called()  # Should not call LLM when max reached

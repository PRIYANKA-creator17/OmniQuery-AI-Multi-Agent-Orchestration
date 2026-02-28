"""Tests for the router node."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from omniquery.nodes.router import _parse_json, create_router_node


class TestParseJson:
    def test_direct_json(self):
        result = _parse_json('{"route": "sql", "confidence": 0.9}')
        assert result["route"] == "sql"

    def test_code_fence_json(self):
        text = '```json\n{"route": "vector", "confidence": 0.8}\n```'
        result = _parse_json(text)
        assert result["route"] == "vector"

    def test_embedded_json(self):
        text = 'The route is {"route": "hybrid", "confidence": 0.7} based on analysis.'
        result = _parse_json(text)
        assert result["route"] == "hybrid"

    def test_invalid_json(self):
        result = _parse_json("no json here")
        assert result == {}


@pytest.mark.asyncio
async def test_router_sql_route():
    llm = AsyncMock()
    llm.ainvoke.return_value = MagicMock(
        content='{"route": "sql", "confidence": 0.9, "reasoning": "numeric query"}'
    )

    router = create_router_node(llm, "ecommerce: products, orders", "enterprise docs")
    state = {"query": "How many orders were placed?"}
    result = await router(state)

    assert result["route"] == "sql"
    assert result["route_confidence"] == 0.9


@pytest.mark.asyncio
async def test_router_low_confidence_fallback():
    llm = AsyncMock()
    llm.ainvoke.return_value = MagicMock(
        content='{"route": "sql", "confidence": 0.3, "reasoning": "unsure"}'
    )

    router = create_router_node(llm, "", "")
    state = {"query": "something ambiguous", "_confidence_threshold": 0.5}
    result = await router(state)

    assert result["route"] == "hybrid"  # Low confidence → hybrid fallback

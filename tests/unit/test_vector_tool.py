"""Tests for the vector retrieval tool."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from omniquery.tools.vector_tool import VectorTool


@pytest.mark.asyncio
async def test_vector_search_success():
    mock_store = MagicMock()
    mock_store.search.return_value = [
        {
            "content": "Remote work policy allows 3 days per week.",
            "metadata": {"title": "Remote Work Policy", "source": "synthetic"},
            "score": 0.35,
        }
    ]

    tool = VectorTool(mock_store)
    result = await tool.execute("What is the remote work policy?")

    assert result.success is True
    assert len(result.data) == 1
    assert "Remote Work Policy" in result.evidence


@pytest.mark.asyncio
async def test_vector_search_empty():
    mock_store = MagicMock()
    mock_store.search.return_value = []

    tool = VectorTool(mock_store)
    result = await tool.execute("something irrelevant")

    assert result.success is True
    assert result.data == []
    assert "No relevant documents" in result.evidence

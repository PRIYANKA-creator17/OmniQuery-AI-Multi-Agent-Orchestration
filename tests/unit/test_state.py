"""Tests for the state schema."""

from __future__ import annotations

from omniquery.state import QueryState


def test_state_creation():
    state: QueryState = {
        "query": "test query",
        "route": "sql",
        "route_confidence": 0.9,
        "reflection_count": 0,
        "max_reflections": 2,
        "tool_results": {},
        "metadata": {},
    }
    assert state["query"] == "test query"
    assert state["route"] == "sql"


def test_state_partial():
    state: QueryState = {"query": "test"}
    assert state["query"] == "test"

"""Integration tests — run the full LangGraph pipeline with mock LLM."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import pytest


def _make_mock_llm(*responses: str) -> AsyncMock:
    """Create a mock LLM that returns responses in order."""
    llm = AsyncMock()
    side_effects = [MagicMock(content=r) for r in responses]
    llm.ainvoke = AsyncMock(side_effect=side_effects)
    return llm


@pytest.fixture
def mock_sql_store(tmp_path):
    """Create a real SQLStore backed by a temp DB."""
    import sqlite3

    db_path = tmp_path / "test.db"
    conn = sqlite3.connect(str(db_path))
    conn.executescript("""
        CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT, price REAL);
        INSERT INTO products VALUES (1, 'Widget', 9.99);
        INSERT INTO products VALUES (2, 'Gadget', 19.99);
    """)
    conn.commit()
    conn.close()

    registry_path = tmp_path / "schema_registry.json"
    registry = {
        "test": {
            "path": str(db_path),
            "tables": {
                "products": [
                    {"name": "id", "type": "INTEGER", "notnull": False, "pk": True},
                    {"name": "name", "type": "TEXT", "notnull": False, "pk": False},
                    {"name": "price", "type": "REAL", "notnull": False, "pk": False},
                ]
            },
        }
    }
    with open(registry_path, "w") as f:
        json.dump(registry, f)

    from omniquery.stores.sql_store import SQLStore

    return SQLStore(str(tmp_path), str(registry_path))


@pytest.mark.asyncio
async def test_sql_route_full_pipeline(mock_sql_store):
    """Test end-to-end: router → supervisor → tool_executor → formatter → reflector."""
    router_response = json.dumps({"route": "sql", "confidence": 0.9, "reasoning": "numeric query"})
    sql_response = "```sql\nSELECT name, price FROM products ORDER BY price DESC LIMIT 2\n```"
    formatter_response = "The most expensive products are Gadget ($19.99) and Widget ($9.99)."
    reflector_response = json.dumps(
        {
            "quality_score": 0.9,
            "issues": [],
            "action": "accept",
            "reason": "Answer matches evidence",
        }
    )

    mock_llm = _make_mock_llm(router_response, sql_response, formatter_response, reflector_response)

    # Build a mock vector store that won't try to load FAISS
    mock_vector_store = MagicMock()
    mock_vector_store.get_collection_summary.return_value = "No docs."
    mock_vector_store.is_loaded = False
    mock_vector_store.search.return_value = []

    from omniquery.nodes.formatter import create_formatter_node
    from omniquery.nodes.reflector import create_reflector_node
    from omniquery.nodes.router import create_router_node
    from omniquery.nodes.supervisor import create_supervisor_node
    from omniquery.nodes.tool_executor import create_tool_executor_node
    from omniquery.tools.base import ToolRegistry
    from omniquery.tools.hybrid_tool import HybridTool
    from omniquery.tools.sql_tool import SQLTool
    from omniquery.tools.vector_tool import VectorTool

    sql_tool = SQLTool(mock_sql_store, mock_llm)
    vector_tool = VectorTool(mock_vector_store)
    hybrid_tool = HybridTool(sql_tool, vector_tool)

    registry = ToolRegistry()
    registry.register(sql_tool)
    registry.register(vector_tool)
    registry.register(hybrid_tool)

    schemas_summary = mock_sql_store.get_all_schemas_summary()

    router = create_router_node(mock_llm, schemas_summary, "No docs.")
    supervisor = create_supervisor_node(mock_llm, registry.available_tools)
    tool_executor = create_tool_executor_node(registry)
    formatter = create_formatter_node(mock_llm)
    reflector = create_reflector_node(mock_llm, quality_threshold=0.7)

    # Run nodes sequentially (simulating the graph without LangGraph overhead)
    state: dict = {
        "query": "What are the most expensive products?",
        "reflection_count": 0,
        "max_reflections": 2,
        "tool_results": {},
        "metadata": {},
    }

    state.update(await router(state))
    assert state["route"] == "sql"

    state.update(await supervisor(state))
    assert state["tool_plan"] == ["sql_query"]

    state.update(await tool_executor(state))
    assert state["tool_results"]["sql_query"]["success"] is True
    assert len(state["sql_result"]) == 2

    state.update(await formatter(state))
    assert "Gadget" in state["draft_answer"]

    state.update(await reflector(state))
    assert state["reflection_action"] == "accept"
    assert state["final_answer"] == state["draft_answer"]


@pytest.mark.asyncio
async def test_reflection_retry_on_low_quality(mock_sql_store):
    """Test that the reflector triggers a retry when quality is low."""
    router_response = json.dumps({"route": "sql", "confidence": 0.85, "reasoning": "data query"})
    sql_response = "```sql\nSELECT COUNT(*) AS total FROM products\n```"
    bad_answer = "There are probably around 100 products."  # hallucinated
    reflector_low = json.dumps(
        {
            "quality_score": 0.4,
            "issues": ["hallucination: 100 not in evidence"],
            "action": "retry_answer",
            "reason": "Answer contains unsupported claims",
        }
    )
    good_answer = "There are 2 products in the database."
    reflector_accept = json.dumps(
        {"quality_score": 0.9, "issues": [], "action": "accept", "reason": "good"}
    )

    mock_llm = _make_mock_llm(
        router_response, sql_response, bad_answer, reflector_low, good_answer, reflector_accept
    )

    mock_vector_store = MagicMock()
    mock_vector_store.get_collection_summary.return_value = "No docs."
    mock_vector_store.is_loaded = False
    mock_vector_store.search.return_value = []

    from omniquery.nodes.formatter import create_formatter_node
    from omniquery.nodes.reflector import create_reflector_node
    from omniquery.nodes.router import create_router_node
    from omniquery.nodes.supervisor import create_supervisor_node
    from omniquery.nodes.tool_executor import create_tool_executor_node
    from omniquery.tools.base import ToolRegistry
    from omniquery.tools.hybrid_tool import HybridTool
    from omniquery.tools.sql_tool import SQLTool
    from omniquery.tools.vector_tool import VectorTool

    sql_tool = SQLTool(mock_sql_store, mock_llm)
    vector_tool = VectorTool(mock_vector_store)
    hybrid_tool = HybridTool(sql_tool, vector_tool)

    registry = ToolRegistry()
    registry.register(sql_tool)
    registry.register(vector_tool)
    registry.register(hybrid_tool)

    schemas_summary = mock_sql_store.get_all_schemas_summary()

    router = create_router_node(mock_llm, schemas_summary, "No docs.")
    supervisor = create_supervisor_node(mock_llm, registry.available_tools)
    tool_executor = create_tool_executor_node(registry)
    formatter = create_formatter_node(mock_llm)
    reflector = create_reflector_node(mock_llm, quality_threshold=0.7)

    state: dict = {
        "query": "How many products are there?",
        "reflection_count": 0,
        "max_reflections": 2,
        "tool_results": {},
        "metadata": {},
    }

    # First pass
    state.update(await router(state))
    state.update(await supervisor(state))
    state.update(await tool_executor(state))
    state.update(await formatter(state))
    state.update(await reflector(state))

    assert state["reflection_action"] == "retry_answer"
    assert state["quality_score"] == 0.4
    assert state["reflection_count"] == 1

    # Retry: formatter re-generates, reflector accepts
    state.update(await formatter(state))
    state.update(await reflector(state))

    assert state["reflection_action"] == "accept"
    assert state["quality_score"] == 0.9
    assert state["reflection_count"] == 2


@pytest.mark.asyncio
async def test_max_reflections_forces_accept():
    """When max_reflections is reached, reflector accepts without LLM call."""
    mock_llm = AsyncMock()

    from omniquery.nodes.reflector import create_reflector_node

    reflector = create_reflector_node(mock_llm, quality_threshold=0.7)

    state: dict = {
        "query": "test",
        "route": "sql",
        "tool_results": {"sql_query": {"evidence": "data"}},
        "draft_answer": "Some answer.",
        "reflection_count": 2,
        "max_reflections": 2,
    }

    result = await reflector(state)
    assert result["reflection_action"] == "accept"
    assert result["final_answer"] == "Some answer."
    mock_llm.ainvoke.assert_not_called()

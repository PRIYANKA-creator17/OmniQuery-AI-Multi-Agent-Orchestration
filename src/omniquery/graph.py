"""LangGraph StateGraph assembly — the system's central orchestration spine."""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from omniquery.config import AppConfig, load_config
from omniquery.llm.provider import get_embeddings, get_llm
from omniquery.nodes.formatter import create_formatter_node
from omniquery.nodes.reflector import create_reflector_node
from omniquery.nodes.router import create_router_node
from omniquery.nodes.supervisor import create_supervisor_node
from omniquery.nodes.tool_executor import create_tool_executor_node
from omniquery.state import QueryState
from omniquery.stores.sql_store import SQLStore
from omniquery.stores.vector_store import VectorStore
from omniquery.tools.base import ToolRegistry
from omniquery.tools.hybrid_tool import HybridTool
from omniquery.tools.sql_tool import SQLTool
from omniquery.tools.vector_tool import VectorTool
from omniquery.utils.logging import get_logger

log = get_logger(__name__)


def _has_more_tools(state: QueryState) -> str:
    """Conditional edge: check if more tools remain in the plan."""
    idx = state.get("current_tool_index", 0)
    plan = state.get("tool_plan", [])
    if idx < len(plan):
        return "continue"
    return "done"


def _reflection_decision(state: QueryState) -> str:
    """Conditional edge: route based on reflector's decision."""
    action = state.get("reflection_action", "accept")
    if action in ("retry_tool", "retry_answer"):
        return action
    return "accept"


def build_graph(config: AppConfig | None = None) -> StateGraph:
    """Construct and compile the full OmniQuery agent graph.

    Returns a compiled LangGraph that can be invoked with:
        result = await graph.ainvoke({"query": "...", ...})
    """
    if config is None:
        config = load_config()

    # ---- Initialize dependencies ----
    llm = get_llm(config)
    embeddings = get_embeddings(config)

    sql_store = SQLStore(config.sql.db_dir, config.sql.schema_registry)
    vector_store = VectorStore(config.vector_store.index_path, embeddings)

    # ---- Build tools ----
    sql_tool = SQLTool(sql_store, llm)
    vector_tool = VectorTool(
        vector_store,
        search_k=config.vector_store.search_k,
        score_threshold=config.vector_store.score_threshold,
    )
    hybrid_tool = HybridTool(sql_tool, vector_tool)

    registry = ToolRegistry()
    registry.register(sql_tool)
    registry.register(vector_tool)
    registry.register(hybrid_tool)

    # ---- Create nodes ----
    schemas_summary = sql_store.get_all_schemas_summary()
    try:
        collections_summary = vector_store.get_collection_summary()
    except Exception:
        collections_summary = "Document collection available."

    router = create_router_node(llm, schemas_summary, collections_summary)
    supervisor = create_supervisor_node(llm, registry.available_tools)
    tool_executor = create_tool_executor_node(registry)
    formatter = create_formatter_node(llm)
    reflector = create_reflector_node(llm, config.reflection.quality_threshold)

    # ---- Assemble graph ----
    graph = StateGraph(QueryState)

    graph.add_node("router", router)
    graph.add_node("supervisor", supervisor)
    graph.add_node("tool_executor", tool_executor)
    graph.add_node("formatter", formatter)
    graph.add_node("reflector", reflector)

    # Edges
    graph.add_edge(START, "router")
    graph.add_edge("router", "supervisor")
    graph.add_edge("supervisor", "tool_executor")

    # After tool execution: loop or move to formatter
    graph.add_conditional_edges(
        "tool_executor",
        _has_more_tools,
        {"continue": "tool_executor", "done": "formatter"},
    )

    graph.add_edge("formatter", "reflector")

    # Reflection decision
    graph.add_conditional_edges(
        "reflector",
        _reflection_decision,
        {
            "accept": END,
            "retry_tool": "supervisor",
            "retry_answer": "formatter",
        },
    )

    compiled = graph.compile()
    log.info("graph_compiled", nodes=list(graph.nodes.keys()))
    return compiled

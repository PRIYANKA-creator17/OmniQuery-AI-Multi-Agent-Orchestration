"""Gradio UI — HuggingFace Spaces entrypoint."""

from __future__ import annotations

import time

import gradio as gr

from omniquery.config import load_config
from omniquery.graph import build_graph
from omniquery.utils.logging import get_logger, setup_logging

setup_logging()
log = get_logger(__name__)

# Build graph at import time
log.info("gradio_initializing")
config = load_config()
graph = build_graph(config)
log.info("gradio_ready")


async def _run_query(query: str, max_reflections: int) -> tuple:
    """Process a query through the agent graph. Async-native for Gradio 5.x."""
    initial_state = {
        "query": query,
        "reflection_count": 0,
        "max_reflections": int(max_reflections),
        "tool_results": {},
        "metadata": {},
    }

    start = time.perf_counter()
    result = await graph.ainvoke(initial_state)
    latency = round((time.perf_counter() - start) * 1000, 1)

    answer = result.get("final_answer", result.get("draft_answer", "No answer generated."))
    route = result.get("route", "unknown")
    confidence = result.get("route_confidence", 0.0)
    sql_query = result.get("sql_query") or "N/A"
    quality = result.get("quality_score", 0.0)
    reflections = result.get("reflection_count", 0)

    # Build metadata display
    meta = {
        "route": route,
        "route_confidence": confidence,
        "quality_score": quality,
        "reflection_count": reflections,
        "latency_ms": latency,
    }

    # Sources from retrieved docs
    sources = []
    for doc in (result.get("retrieved_docs") or []):
        title = doc.get("metadata", {}).get("title", "")
        if title:
            sources.append(title)
    if sources:
        meta["sources"] = sources

    return answer, route, confidence, sql_query, quality, reflections, meta


demo = gr.Interface(
    fn=_run_query,
    inputs=[
        gr.Textbox(
            label="Query",
            placeholder="Ask about data or documents...",
            lines=2,
        ),
        gr.Slider(0, 5, value=2, step=1, label="Max Reflections"),
    ],
    outputs=[
        gr.Textbox(label="Answer"),
        gr.Textbox(label="Route Taken"),
        gr.Number(label="Route Confidence"),
        gr.Code(label="Generated SQL", language="sql"),
        gr.Number(label="Quality Score"),
        gr.Number(label="Reflection Rounds"),
        gr.JSON(label="Metadata"),
    ],
    title="OmniQuery-AI: Multi-Agent Query System",
    description=(
        "Routes queries to SQL, vector search, or hybrid paths using LangGraph "
        "multi-agent orchestration with reflection-based self-correction.\n\n"
        "**SQL queries** go to the ecommerce database (50K orders, 500 products).\n"
        "**Document queries** search 500 enterprise documents via FAISS.\n"
        "**Hybrid queries** combine both data sources."
    ),
    examples=[
        ["What are the top 5 products by total revenue?", 2],
        ["What is our remote work policy?", 2],
        ["How does our SLA compare to actual response times?", 2],
        ["How many orders were placed in 2024?", 1],
        ["Explain the password reset procedure", 1],
    ],
    theme=gr.themes.Soft(),
)

if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=7860)

"""API route definitions with concurrency controls."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException, Request

from api.schemas import HealthResponse, QueryRequest, QueryResponse
from omniquery.utils.logging import get_logger

log = get_logger(__name__)

router = APIRouter()

_inference_semaphore: asyncio.Semaphore | None = None


def _get_semaphore(config) -> asyncio.Semaphore:
    """Lazy-init semaphore sized to config.api.max_concurrent_queries."""
    global _inference_semaphore
    if _inference_semaphore is None:
        _inference_semaphore = asyncio.Semaphore(config.api.max_concurrent_queries)
    return _inference_semaphore


@router.post("/query", response_model=QueryResponse)
async def query_endpoint(request: Request, body: QueryRequest) -> QueryResponse:
    """Run a query through the OmniQuery agent graph."""
    graph = request.app.state.graph
    config = request.app.state.config
    sem = _get_semaphore(config)

    # Backpressure: reject if all inference slots are busy
    try:
        await asyncio.wait_for(sem.acquire(), timeout=5.0)
    except TimeoutError as exc:
        raise HTTPException(
            status_code=429,
            detail="Server busy — all inference slots occupied. Retry shortly.",
        ) from exc

    try:
        initial_state = {
            "query": body.query,
            "reflection_count": 0,
            "max_reflections": body.max_reflections,
            "tool_results": {},
            "metadata": {},
        }

        start = time.perf_counter()
        result = await asyncio.wait_for(
            graph.ainvoke(initial_state),
            timeout=config.api.request_timeout,
        )
        latency_ms = (time.perf_counter() - start) * 1000

    except TimeoutError as exc:
        raise HTTPException(
            status_code=504,
            detail=f"Query timed out after {config.api.request_timeout}s.",
        ) from exc
    except Exception as e:
        log.error("query_execution_failed", error=str(e), query=body.query[:100])
        raise HTTPException(status_code=500, detail="Internal query execution error.") from e
    finally:
        sem.release()

    # Extract sources from retrieved docs
    sources = []
    for doc in result.get("retrieved_docs") or []:
        title = doc.get("metadata", {}).get("title", "")
        if title:
            sources.append(title)

    return QueryResponse(
        answer=result.get("final_answer", result.get("draft_answer", "No answer generated.")),
        route=result.get("route", "unknown"),
        confidence=result.get("route_confidence", 0.0),
        sql_query=result.get("sql_query"),
        sources=sources,
        reflection_count=result.get("reflection_count", 0),
        quality_score=result.get("quality_score", 0.0),
        latency_ms=round(latency_ms, 1),
        metadata=result.get("metadata", {}),
    )


@router.get("/health", response_model=HealthResponse)
async def health_endpoint(request: Request) -> HealthResponse:
    """Health check — verifies Ollama, DB, FAISS index, and graph status."""
    config = request.app.state.config
    checks: dict[str, str] = {}

    # Check Ollama
    if config.llm.provider == "ollama":
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.get(f"{config.llm.base_url}/api/tags")
                checks["ollama"] = "ok" if resp.status_code == 200 else "degraded"
        except Exception:
            checks["ollama"] = "unreachable"
    else:
        checks["ollama"] = "not_applicable"

    # Check graph built successfully
    graph = getattr(request.app.state, "graph", None)
    checks["graph"] = "ok" if graph is not None else "not_built"

    # Check SQLite database
    db_dir = Path(config.sql.db_dir)
    db_files = list(db_dir.glob("*.db")) if db_dir.exists() else []
    checks["database"] = "ok" if db_files else "missing"

    # Check FAISS index
    index_path = Path(config.vector_store.index_path)
    faiss_ok = (index_path / "index.faiss").exists() and (index_path / "index.pkl").exists()
    checks["vector_index"] = "ok" if faiss_ok else "missing"

    overall = "ok" if all(v in ("ok", "not_applicable") for v in checks.values()) else "degraded"

    return HealthResponse(
        status=overall,
        model=config.llm.model,
        vector_store="faiss",
        checks=checks,
    )

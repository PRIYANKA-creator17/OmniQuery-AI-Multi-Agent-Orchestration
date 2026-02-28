"""FastAPI application factory with production-grade lifecycle management."""

from __future__ import annotations

from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes import router
from omniquery.config import load_config
from omniquery.graph import build_graph
from omniquery.utils.logging import get_logger, setup_logging

setup_logging()
log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize graph and verify dependencies on startup."""
    config = load_config()
    app.state.config = config

    # Verify Ollama connectivity before building the graph
    if config.llm.provider == "ollama":
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(f"{config.llm.base_url}/api/tags")
                resp.raise_for_status()
                models = [m["name"] for m in resp.json().get("models", [])]
                # Ollama model names may include tags; check prefix match
                model_found = any(
                    m == config.llm.model or m.startswith(f"{config.llm.model}:") for m in models
                )
                if not model_found:
                    log.warning(
                        "ollama_model_not_found",
                        requested=config.llm.model,
                        available=models,
                        hint=f"Run: ollama pull {config.llm.model}",
                    )
        except httpx.ConnectError:
            log.error(
                "ollama_unreachable",
                base_url=config.llm.base_url,
                hint="Is Ollama running? Start with: ollama serve",
            )
        except Exception as e:
            log.warning("ollama_health_check_failed", error=str(e))

    log.info("building_graph", model=config.llm.model)
    app.state.graph = build_graph(config)
    log.info("startup_complete", model=config.llm.model)
    yield
    log.info("shutdown")


app = FastAPI(
    title="OmniQuery-AI",
    description="Multi-agent query orchestration with SQL and vector retrieval",
    version="0.1.0",
    lifespan=lifespan,
)


def _configure_cors(app: FastAPI) -> None:
    """Apply CORS from config. Called after app creation."""
    config = load_config()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.api.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Request-ID"],
    )


_configure_cors(app)
app.include_router(router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api.main:app", host="0.0.0.0", port=8000, reload=False)

"""Pydantic request/response models for the API."""

from __future__ import annotations

from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=1000, description="Natural language query")
    max_reflections: int = Field(default=2, ge=0, le=5, description="Max reflection iterations")


class QueryResponse(BaseModel):
    answer: str
    route: str
    confidence: float
    sql_query: str | None = None
    sources: list[str] = []
    reflection_count: int = 0
    quality_score: float = 0.0
    latency_ms: float = 0.0
    metadata: dict = {}


class HealthResponse(BaseModel):
    status: str
    model: str
    vector_store: str
    checks: dict[str, str] = {}

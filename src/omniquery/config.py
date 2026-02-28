"""Configuration loader: YAML base + environment variable overrides."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_PROJECT_ROOT = Path(__file__).resolve().parents[2]


class LLMConfig(BaseModel):
    provider: str = "ollama"
    model: str = "phi"
    base_url: str = "http://localhost:11434"
    temperature: float = 0.1
    num_predict: int = 1024
    request_timeout: int = 120


class EmbeddingsConfig(BaseModel):
    model: str = "all-MiniLM-L6-v2"
    device: str = "cpu"


class VectorStoreConfig(BaseModel):
    index_path: str = "data/processed/faiss_index"
    search_k: int = 5
    score_threshold: float = 1.2


class SQLConfig(BaseModel):
    db_dir: str = "data/processed"
    schema_registry: str = "data/processed/schema_registry.json"
    query_timeout: int = 5
    max_rows: int = 100


class RouterConfig(BaseModel):
    confidence_threshold: float = 0.5


class ReflectionConfig(BaseModel):
    max_iterations: int = 2
    quality_threshold: float = 0.7


class APIConfig(BaseModel):
    cors_origins: list[str] = ["http://localhost:7860", "http://localhost:8000"]
    max_concurrent_queries: int = 2
    request_timeout: int = 300


class LoggingConfig(BaseModel):
    level: str = "INFO"


class AppConfig(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="OMNIQUERY_",
        env_nested_delimiter="__",
        extra="ignore",
    )

    llm: LLMConfig = Field(default_factory=LLMConfig)
    embeddings: EmbeddingsConfig = Field(default_factory=EmbeddingsConfig)
    vector_store: VectorStoreConfig = Field(default_factory=VectorStoreConfig)
    sql: SQLConfig = Field(default_factory=SQLConfig)
    router: RouterConfig = Field(default_factory=RouterConfig)
    reflection: ReflectionConfig = Field(default_factory=ReflectionConfig)
    api: APIConfig = Field(default_factory=APIConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)


def _resolve_path(p: str) -> str:
    """Resolve relative paths against project root."""
    path = Path(p)
    if not path.is_absolute():
        path = _PROJECT_ROOT / path
    return str(path)


def load_config(config_path: str | None = None) -> AppConfig:
    """Load config from YAML, then overlay environment variables.

    Priority: env vars > YAML values > defaults.
    Env var format: OMNIQUERY_<SECTION>__<KEY> (e.g. OMNIQUERY_LLM__MODEL=phi).
    """
    if config_path is None:
        config_path = os.environ.get(
            "OMNIQUERY_CONFIG", str(_PROJECT_ROOT / "config" / "default.yaml")
        )

    raw: dict[str, Any] = {}
    cfg_file = Path(config_path)
    if cfg_file.exists():
        with open(cfg_file) as f:
            raw = yaml.safe_load(f) or {}

    # Pydantic Settings handles env var overlay automatically via model_config
    config = AppConfig(**raw)

    # Resolve relative paths
    config.vector_store.index_path = _resolve_path(config.vector_store.index_path)
    config.sql.db_dir = _resolve_path(config.sql.db_dir)
    config.sql.schema_registry = _resolve_path(config.sql.schema_registry)

    return config

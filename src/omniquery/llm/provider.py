"""LLM provider factory — thread-safe singleton with pluggable backends."""

from __future__ import annotations

import os
import threading
from typing import Any

from omniquery.config import AppConfig
from omniquery.utils.logging import get_logger

log = get_logger(__name__)

_llm_instance: Any = None
_embeddings_instance: Any = None
_llm_lock = threading.Lock()
_embeddings_lock = threading.Lock()


def get_llm(config: AppConfig | None = None) -> Any:
    """Return a cached LLM instance. Thread-safe."""
    global _llm_instance
    if _llm_instance is not None:
        return _llm_instance

    with _llm_lock:
        # Double-check after acquiring lock
        if _llm_instance is not None:
            return _llm_instance

        if config is None:
            from omniquery.config import load_config

            config = load_config()

        provider = config.llm.provider

        if provider == "huggingface":
            from langchain_community.llms import HuggingFaceEndpoint

            _llm_instance = HuggingFaceEndpoint(
                repo_id=config.llm.model,
                huggingfacehub_api_token=os.environ.get("HF_TOKEN"),
                task="text-generation",
                model_kwargs={
                    "temperature": config.llm.temperature,
                    "max_new_tokens": config.llm.num_predict,
                },
            )
            log.info("llm_initialized", provider="huggingface", model=config.llm.model)
        else:
            from langchain_ollama import ChatOllama

            _llm_instance = ChatOllama(
                model=config.llm.model,
                base_url=config.llm.base_url,
                temperature=config.llm.temperature,
                num_predict=config.llm.num_predict,
                timeout=config.llm.request_timeout,
            )
            log.info("llm_initialized", provider="ollama", model=config.llm.model)

        return _llm_instance


def get_embeddings(config: AppConfig | None = None) -> Any:
    """Return a cached embedding model. Thread-safe."""
    global _embeddings_instance
    if _embeddings_instance is not None:
        return _embeddings_instance

    with _embeddings_lock:
        # Double-check after acquiring lock
        if _embeddings_instance is not None:
            return _embeddings_instance

        if config is None:
            from omniquery.config import load_config

            config = load_config()

        from langchain_huggingface import HuggingFaceEmbeddings

        _embeddings_instance = HuggingFaceEmbeddings(
            model_name=config.embeddings.model,
            model_kwargs={"device": config.embeddings.device},
            encode_kwargs={"normalize_embeddings": True},
        )
        log.info("embeddings_initialized", model=config.embeddings.model)
        return _embeddings_instance


def reset_instances() -> None:
    """Reset cached instances. Used in tests."""
    global _llm_instance, _embeddings_instance
    with _llm_lock:
        _llm_instance = None
    with _embeddings_lock:
        _embeddings_instance = None

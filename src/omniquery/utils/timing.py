"""Latency measurement utilities."""

from __future__ import annotations

import time
from collections.abc import Callable
from functools import wraps
from typing import Any

from omniquery.utils.logging import get_logger

log = get_logger(__name__)


def timed(func: Callable) -> Callable:
    """Decorator that logs execution time without polluting LangGraph state.

    Previous version injected '_latency_ms' into the returned dict, which
    leaked into QueryState and was overwritten by each subsequent node.
    Now logs timing externally via structlog.
    """

    @wraps(func)
    async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
        start = time.perf_counter()
        result = await func(*args, **kwargs)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        log.info("node_latency", node=func.__name__, latency_ms=elapsed_ms)
        return result

    @wraps(func)
    def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
        start = time.perf_counter()
        result = func(*args, **kwargs)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        log.info("node_latency", node=func.__name__, latency_ms=elapsed_ms)
        return result

    import asyncio

    if asyncio.iscoroutinefunction(func):
        return async_wrapper
    return sync_wrapper

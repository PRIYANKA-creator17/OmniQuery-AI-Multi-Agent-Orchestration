"""Latency metrics: P50, P95, P99 percentiles."""

from __future__ import annotations

from typing import Any


def compute_latency_metrics(latencies_ms: list[float]) -> dict[str, Any]:
    """Compute percentile latency statistics.

    Args:
        latencies_ms: List of latency measurements in milliseconds.

    Returns:
        Dict with P50, P95, P99, mean, min, max.
    """
    if not latencies_ms:
        return {"p50_ms": 0, "p95_ms": 0, "p99_ms": 0, "mean_ms": 0, "num_samples": 0}

    sorted_latencies = sorted(latencies_ms)
    n = len(sorted_latencies)

    def _percentile(p: float) -> float:
        idx = int(p / 100.0 * (n - 1))
        return sorted_latencies[min(idx, n - 1)]

    return {
        "p50_ms": round(_percentile(50), 1),
        "p95_ms": round(_percentile(95), 1),
        "p99_ms": round(_percentile(99), 1),
        "mean_ms": round(sum(sorted_latencies) / n, 1),
        "min_ms": round(sorted_latencies[0], 1),
        "max_ms": round(sorted_latencies[-1], 1),
        "num_samples": n,
    }

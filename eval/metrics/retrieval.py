"""Retrieval quality metrics: NDCG@k, Recall@k, MRR."""

from __future__ import annotations

import math
from typing import Any


def _dcg(relevances: list[float], k: int) -> float:
    """Discounted cumulative gain at k."""
    return sum(rel / math.log2(i + 2) for i, rel in enumerate(relevances[:k]))


def _ndcg_at_k(relevant_ids: set, retrieved_ids: list[str], k: int) -> float:
    """Normalized DCG at k."""
    relevances = [1.0 if rid in relevant_ids else 0.0 for rid in retrieved_ids[:k]]
    ideal = sorted(relevances, reverse=True)
    dcg = _dcg(relevances, k)
    idcg = _dcg(ideal, k)
    return dcg / idcg if idcg > 0 else 0.0


def _recall_at_k(relevant_ids: set, retrieved_ids: list[str], k: int) -> float:
    """Recall at k: fraction of relevant docs found in top-k."""
    if not relevant_ids:
        return 0.0
    found = sum(1 for rid in retrieved_ids[:k] if rid in relevant_ids)
    return found / len(relevant_ids)


def _mrr(relevant_ids: set, retrieved_ids: list[str]) -> float:
    """Mean Reciprocal Rank: 1/rank of first relevant result."""
    for i, rid in enumerate(retrieved_ids):
        if rid in relevant_ids:
            return 1.0 / (i + 1)
    return 0.0


def compute_retrieval_metrics(
    queries: list[dict[str, Any]],
    k: int = 5,
) -> dict[str, Any]:
    """Compute retrieval metrics over a set of queries.

    Each query dict should have:
        - relevant_ids: set or list of relevant document IDs
        - retrieved_ids: list of retrieved document IDs (ordered by rank)

    Returns:
        Dict with aggregated NDCG@k, Recall@k, MRR.
    """
    ndcg_scores = []
    recall_scores = []
    mrr_scores = []

    for q in queries:
        rel = set(q["relevant_ids"]) if isinstance(q["relevant_ids"], list) else q["relevant_ids"]
        ret = q["retrieved_ids"]

        ndcg_scores.append(_ndcg_at_k(rel, ret, k))
        recall_scores.append(_recall_at_k(rel, ret, k))
        mrr_scores.append(_mrr(rel, ret))

    n = len(queries) or 1
    return {
        f"ndcg@{k}": round(sum(ndcg_scores) / n, 4),
        f"recall@{k}": round(sum(recall_scores) / n, 4),
        "mrr": round(sum(mrr_scores) / n, 4),
        "num_queries": len(queries),
    }

"""Evaluation pipeline runner — orchestrates all metric computations."""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from eval.metrics.faithfulness import compute_faithfulness_metrics, score_faithfulness
from eval.metrics.latency import compute_latency_metrics
from eval.metrics.retrieval import compute_retrieval_metrics
from eval.metrics.routing import compute_routing_metrics
from omniquery.utils.logging import get_logger, setup_logging

setup_logging()
log = get_logger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
EVAL_DIR = PROJECT_ROOT / "data" / "eval"
REPORTS_DIR = PROJECT_ROOT / "eval" / "reports"

# CPU-friendly defaults — prevents hour-long evals on small machines
DEFAULT_ROUTING_LIMIT = 10
DEFAULT_RETRIEVAL_LIMIT = 5
DEFAULT_E2E_LIMIT = 5
PER_QUERY_TIMEOUT_S = 180  # 3 minutes per query


async def _run_with_timeout(coro, timeout: float = PER_QUERY_TIMEOUT_S):
    """Wrap an async call with a timeout, return None on timeout."""
    try:
        return await asyncio.wait_for(coro, timeout=timeout)
    except TimeoutError:
        return None


async def _eval_routing(graph: Any, config: Any, limit: int) -> dict[str, Any]:
    """Evaluate routing accuracy."""
    gold_path = EVAL_DIR / "routing_gold.jsonl"
    if not gold_path.exists():
        return {"error": "routing_gold.jsonl not found"}

    examples = []
    with open(gold_path) as f:
        for line in f:
            examples.append(json.loads(line))

    if limit > 0:
        examples = examples[:limit]

    predictions = []
    ground_truth = []

    for i, ex in enumerate(examples, 1):
        log.info("eval_routing", index=i, total=len(examples), query=ex["query"][:60])

        initial_state = {
            "query": ex["query"],
            "reflection_count": 0,
            "max_reflections": 0,  # Skip reflection for routing-only eval
            "tool_results": {},
            "metadata": {},
        }

        try:
            result = await _run_with_timeout(graph.ainvoke(initial_state))
            if result is None:
                predictions.append("timeout")
                log.warning("eval_routing_timeout", query=ex["query"][:60])
            else:
                route = result.get("route", "unknown")
                predictions.append(route)
                log.info("eval_routing_result", route=route, expected=ex["expected_route"])
        except Exception as e:
            predictions.append("error")
            log.error("eval_routing_error", error=str(e))

        ground_truth.append(ex["expected_route"])

    return compute_routing_metrics(predictions, ground_truth)


async def _eval_retrieval(graph: Any, config: Any, limit: int) -> dict[str, Any]:
    """Evaluate retrieval quality."""
    gold_path = EVAL_DIR / "retrieval_gold.jsonl"
    if not gold_path.exists():
        return {"error": "retrieval_gold.jsonl not found"}

    examples = []
    with open(gold_path) as f:
        for line in f:
            examples.append(json.loads(line))

    if limit > 0:
        examples = examples[:limit]

    query_results = []
    for i, ex in enumerate(examples, 1):
        log.info("eval_retrieval", index=i, total=len(examples), query=ex["query"][:60])

        initial_state = {
            "query": ex["query"],
            "reflection_count": 0,
            "max_reflections": 1,
            "tool_results": {},
            "metadata": {},
        }

        try:
            result = await _run_with_timeout(graph.ainvoke(initial_state))
            if result is None:
                retrieved_ids = []
                log.warning("eval_retrieval_timeout")
            else:
                retrieved = result.get("retrieved_docs", []) or []
                retrieved_ids = [
                    str(d.get("metadata", {}).get("id", i)) for i, d in enumerate(retrieved)
                ]
                log.info("eval_retrieval_result", num_docs=len(retrieved_ids))
        except Exception:
            retrieved_ids = []
            log.error("eval_retrieval_error")

        query_results.append(
            {
                "relevant_ids": [str(x) for x in ex["relevant_doc_ids"]],
                "retrieved_ids": retrieved_ids,
            }
        )

    return compute_retrieval_metrics(query_results, k=5)


async def _eval_e2e(graph: Any, llm: Any, config: Any, limit: int) -> dict[str, Any]:
    """End-to-end evaluation: faithfulness + latency."""
    gold_path = EVAL_DIR / "sql_gold.jsonl"
    if not gold_path.exists():
        return {"error": "sql_gold.jsonl not found"}

    examples = []
    with open(gold_path) as f:
        for line in f:
            examples.append(json.loads(line))

    if limit > 0:
        examples = examples[:limit]

    latencies = []
    faithfulness_scores = []

    for i, ex in enumerate(examples, 1):
        log.info("eval_e2e", index=i, total=len(examples), query=ex["query"][:60])

        initial_state = {
            "query": ex["query"],
            "reflection_count": 0,
            "max_reflections": 2,
            "tool_results": {},
            "metadata": {},
        }

        start = time.perf_counter()
        try:
            result = await _run_with_timeout(graph.ainvoke(initial_state))
            elapsed = (time.perf_counter() - start) * 1000
            latencies.append(elapsed)

            if result is None:
                log.warning("eval_e2e_timeout", latency_ms=elapsed)
                continue

            # Score faithfulness
            evidence = ""
            for tr in (result.get("tool_results") or {}).values():
                evidence += tr.get("evidence", "") + "\n"

            score = await _run_with_timeout(
                score_faithfulness(
                    llm,
                    query=ex["query"],
                    evidence=evidence,
                    answer=result.get("final_answer", ""),
                ),
                timeout=120,
            )
            if score:
                faithfulness_scores.append(score)
                log.info("eval_e2e_result", faithfulness=score["score"], latency_ms=elapsed)
            else:
                log.warning("eval_e2e_faithfulness_timeout", latency_ms=elapsed)
        except Exception as e:
            elapsed = (time.perf_counter() - start) * 1000
            latencies.append(elapsed)
            log.error("eval_e2e_error", error=str(e), latency_ms=elapsed)

    return {
        "faithfulness": compute_faithfulness_metrics(faithfulness_scores),
        "latency": compute_latency_metrics(latencies),
    }


async def run_evaluation(config: Any = None, full: bool = False) -> dict[str, Any]:
    """Run the complete evaluation pipeline."""
    from omniquery.config import load_config
    from omniquery.graph import build_graph
    from omniquery.llm.provider import get_llm

    if config is None:
        config = load_config()

    routing_limit = 0 if full else DEFAULT_ROUTING_LIMIT
    retrieval_limit = 0 if full else DEFAULT_RETRIEVAL_LIMIT
    e2e_limit = 0 if full else DEFAULT_E2E_LIMIT

    log.info(
        "eval_starting",
        model=config.llm.model,
        mode="full" if full else "quick",
        routing_limit=routing_limit or "all",
        retrieval_limit=retrieval_limit or "all",
        e2e_limit=e2e_limit or "all",
    )

    graph = build_graph(config)
    llm = get_llm(config)

    report: dict[str, Any] = {
        "timestamp": datetime.now(UTC).isoformat(),
        "config": {
            "model": config.llm.model,
            "embedding": config.embeddings.model,
            "vector_store": "faiss",
            "mode": "full" if full else "quick",
        },
    }

    log.info("eval_phase", phase="routing")
    report["routing"] = await _eval_routing(graph, config, routing_limit)
    log.info("eval_routing_complete", accuracy=report["routing"].get("accuracy", "N/A"))

    log.info("eval_phase", phase="retrieval")
    report["retrieval"] = await _eval_retrieval(graph, config, retrieval_limit)
    log.info("eval_retrieval_complete", mrr=report["retrieval"].get("mrr", "N/A"))

    log.info("eval_phase", phase="e2e")
    report["e2e"] = await _eval_e2e(graph, llm, config, e2e_limit)
    log.info(
        "eval_e2e_complete",
        faithfulness=report["e2e"].get("faithfulness", {}).get("mean_score", "N/A"),
        p50=report["e2e"].get("latency", {}).get("p50_ms", "N/A"),
    )

    # Save report
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = REPORTS_DIR / f"eval_report_{ts}.json"
    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)
    log.info("eval_report_saved", path=str(report_path))

    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="OmniQuery-AI Evaluation Pipeline")
    parser.add_argument(
        "--full",
        action="store_true",
        help="Run full eval sets instead of CPU-friendly caps",
    )
    args = parser.parse_args()

    report = asyncio.run(run_evaluation(full=args.full))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

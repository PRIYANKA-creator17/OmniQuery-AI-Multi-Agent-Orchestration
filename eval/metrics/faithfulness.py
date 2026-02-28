"""Faithfulness evaluation: LLM-as-judge scoring."""

from __future__ import annotations

import json
import re
from typing import Any

FAITHFULNESS_PROMPT = """Rate the faithfulness of this answer on a scale of 1-5.

Question: {query}
Evidence: {evidence}
Answer: {answer}

Scoring:
5 = Fully grounded in evidence, no hallucination
4 = Mostly grounded, minor unsupported details
3 = Partially grounded, some claims not in evidence
2 = Mostly ungrounded, significant hallucination
1 = Completely ungrounded or contradicts evidence

Respond in JSON: {{"score": <int 1-5>, "reason": "<brief explanation>"}}"""


async def score_faithfulness(
    llm: Any,
    query: str,
    evidence: str,
    answer: str,
) -> dict[str, Any]:
    """Score a single answer for faithfulness using LLM-as-judge."""
    prompt = FAITHFULNESS_PROMPT.format(query=query, evidence=evidence, answer=answer)

    try:
        response = await llm.ainvoke(prompt)
        match = re.search(r"\{.*\}", response.content, re.DOTALL)
        if match:
            parsed = json.loads(match.group(0))
            return {
                "score": int(parsed.get("score", 3)),
                "reason": parsed.get("reason", ""),
            }
    except Exception:
        pass

    return {"score": 3, "reason": "parse_failure"}


def compute_faithfulness_metrics(scores: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate faithfulness scores."""
    values = [s["score"] for s in scores]
    if not values:
        return {"mean_score": 0.0, "num_examples": 0}

    distribution = {i: values.count(i) for i in range(1, 6)}
    return {
        "mean_score": round(sum(values) / len(values), 2),
        "min_score": min(values),
        "max_score": max(values),
        "score_distribution": distribution,
        "num_examples": len(values),
    }

"""Router node: classifies query intent into sql/vector/hybrid."""

from __future__ import annotations

import json
import re
from typing import Any

from omniquery.llm.prompts import ROUTER_PROMPT
from omniquery.state import QueryState
from omniquery.utils.logging import get_logger
from omniquery.utils.timing import timed

log = get_logger(__name__)


def _parse_json(text: str) -> dict[str, Any]:
    """Extract JSON from LLM response, handling markdown fences."""
    # Try direct parse
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        pass

    # Try extracting from code fence
    match = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            pass

    # Try finding JSON object in text
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass

    return {}


def create_router_node(llm: Any, schemas_summary: str, collections_summary: str):
    """Factory for router node with injected dependencies."""

    @timed
    async def router_node(state: QueryState) -> dict:
        query = state["query"]

        prompt = ROUTER_PROMPT.format(
            query=query,
            schemas_summary=schemas_summary,
            collections_summary=collections_summary,
        )

        try:
            response = await llm.ainvoke(prompt)
            parsed = _parse_json(response.content)
        except Exception as e:
            log.error("router_llm_error", error=str(e))
            parsed = {}

        route = parsed.get("route", "hybrid")
        confidence = parsed.get("confidence", 0.5)
        reasoning = parsed.get("reasoning", "fallback to hybrid")

        # Validate route
        if route not in ("sql", "vector", "hybrid"):
            route = "hybrid"
            confidence = 0.3

        # Low confidence → default to hybrid (safest)
        if confidence < state.get("_confidence_threshold", 0.5):
            log.info("low_confidence_fallback", original_route=route, confidence=confidence)
            route = "hybrid"

        log.info("route_decided", route=route, confidence=confidence, reasoning=reasoning)

        return {
            "route": route,
            "route_confidence": confidence,
            "route_reasoning": reasoning,
        }

    return router_node

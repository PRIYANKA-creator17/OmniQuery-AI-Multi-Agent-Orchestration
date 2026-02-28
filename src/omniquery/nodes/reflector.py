"""Reflector node: validates answer quality and decides accept/retry."""

from __future__ import annotations

import json
import re
from typing import Any

from omniquery.llm.prompts import REFLECTOR_PROMPT
from omniquery.state import QueryState
from omniquery.utils.evidence import compile_evidence
from omniquery.utils.logging import get_logger
from omniquery.utils.timing import timed

log = get_logger(__name__)


def _parse_reflection(text: str) -> dict[str, Any]:
    """Parse reflector JSON output with fallbacks."""
    # Try direct parse
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        pass

    # Try code fence
    match = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            pass

    # Try embedded JSON object
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass

    # Fallback: accept with low confidence
    log.warning("reflector_parse_failed", raw=text[:200])
    return {
        "quality_score": 0.5,
        "issues": ["reflector_parse_failure"],
        "action": "accept",
        "reason": "Could not parse reflection — accepting with low confidence",
    }


def create_reflector_node(llm: Any, quality_threshold: float = 0.7):
    """Factory for reflector node."""

    @timed
    async def reflector_node(state: QueryState) -> dict:
        query = state["query"]
        route = state.get("route", "unknown")
        tool_results = state.get("tool_results", {})
        evidence = compile_evidence(tool_results)
        draft_answer = state.get("draft_answer", "")
        reflection_count = state.get("reflection_count", 0)
        max_reflections = state.get("max_reflections", 2)

        # If max reflections reached, force accept
        if reflection_count >= max_reflections:
            log.info("max_reflections_reached", count=reflection_count)
            return {
                "reflection_count": reflection_count,
                "quality_score": state.get("quality_score", 0.5),
                "quality_issues": ["max_reflections_reached"],
                "reflection_action": "accept",
                "final_answer": draft_answer,
            }

        prompt = REFLECTOR_PROMPT.format(
            query=query,
            route=route,
            evidence=evidence,
            draft_answer=draft_answer,
        )

        try:
            response = await llm.ainvoke(prompt)
            parsed = _parse_reflection(response.content)
        except Exception as e:
            log.error("reflector_llm_error", error=str(e))
            parsed = {
                "quality_score": 0.5,
                "issues": [f"reflector_error: {e}"],
                "action": "accept",
                "reason": "Reflector failed — accepting draft",
            }

        quality_score = float(parsed.get("quality_score", 0.5))
        issues = parsed.get("issues", [])
        action = parsed.get("action", "accept")

        # Validate action
        if action not in ("accept", "retry_tool", "retry_answer"):
            action = "accept"

        # Override: if score is high enough, always accept
        if quality_score >= quality_threshold and action != "accept":
            action = "accept"

        log.info(
            "reflection_result",
            quality_score=quality_score,
            action=action,
            issues=issues,
            reflection_count=reflection_count + 1,
        )

        result = {
            "reflection_count": reflection_count + 1,
            "quality_score": quality_score,
            "quality_issues": issues,
            "reflection_action": action,
        }

        if action == "accept":
            result["final_answer"] = draft_answer

        return result

    return reflector_node

"""Formatter node: generates draft answer from tool evidence."""

from __future__ import annotations

from typing import Any

from omniquery.llm.prompts import FORMATTER_PROMPT
from omniquery.state import QueryState
from omniquery.utils.evidence import compile_evidence
from omniquery.utils.logging import get_logger
from omniquery.utils.timing import timed

log = get_logger(__name__)


def create_formatter_node(llm: Any):
    """Factory for formatter node."""

    @timed
    async def formatter_node(state: QueryState) -> dict:
        query = state["query"]
        tool_results = state.get("tool_results", {})
        evidence = compile_evidence(tool_results)

        # Quality feedback for retries
        quality_feedback = ""
        issues = state.get("quality_issues", [])
        if issues and state.get("reflection_action") == "retry_answer":
            quality_feedback = (
                f"\nYour previous answer had these issues: {', '.join(issues)}\n"
                "Generate a better answer that avoids these problems."
            )

        prompt = FORMATTER_PROMPT.format(
            query=query,
            evidence=evidence,
            quality_feedback=quality_feedback,
        )

        try:
            response = await llm.ainvoke(prompt)
            draft = response.content.strip()
        except Exception as e:
            log.error("formatter_llm_error", error=str(e))
            draft = f"I encountered an error generating an answer: {e}"

        log.info("draft_answer_generated", length=len(draft))

        return {"draft_answer": draft}

    return formatter_node

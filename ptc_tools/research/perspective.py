"""STORM-inspired perspective discovery for research decomposition.

Discovers distinct expert perspectives for a topic by analyzing related articles.
Based on Stanford's STORM paper (arxiv 2402.14207) — the perspective discovery
stage, not the full interview/article pipeline.

Use for multi-facet research (depth calibration rows 3-4 only).
Do NOT use for simple factual lookups — overhead is 3 web fetches + 1 LLM call.
"""

from __future__ import annotations

import logging
from typing import Callable

logger = logging.getLogger(__name__)


def discover_perspectives(
    topic: str,
    fetch_fn: Callable[[str], list[str]] | None = None,
    num_related: int = 3,
) -> dict:
    """Discover expert perspectives for a research topic.

    Instead of ad-hoc splitting ("research X" and "research Y"), this searches
    for related articles and builds a prompt for the agent's LLM to extract
    distinct expert viewpoints.

    The function does NOT call an LLM itself — it prepares the prompt and
    returns it, so the agent controls which model processes it.

    Args:
        topic: The research topic to decompose.
        fetch_fn: Function(query) -> list[str] for fetching search snippets.
                  REQUIRED — there is no default because scraping Google directly
                  doesn't work. Pass a function that wraps Tavily, WebSearch, or
                  your preferred search tool.
        num_related: Number of related article searches to do (default 3).

    Returns:
        {"prompt": str, "snippets_found": int, "topic": str,
         "instruction": str}
        Send the prompt to your LLM to get perspectives.
        Assign one perspective per scout.

    Example:
        # Using Tavily:
        from ptc_tools.research import search_tavily, discover_perspectives
        def search(q):
            r = search_tavily(q, max_results=3)
            return [hit["content"] for hit in r.get("results", [])]

        result = discover_perspectives("async Python ORM comparison", fetch_fn=search)
        # Send result["prompt"] to LLM → get 3-4 personas → assign to scouts
    """
    if fetch_fn is None:
        return {
            "prompt": "",
            "snippets_found": 0,
            "topic": topic,
            "instruction": "ERROR: fetch_fn is required. Pass a function that wraps "
                           "Tavily or WebSearch. See docstring for example.",
        }

    related_queries = [
        f"{topic} guide tutorial",
        f"{topic} comparison review",
        f"{topic} best practices production",
    ]

    snippets: list[str] = []
    for q in related_queries[:num_related]:
        try:
            results = fetch_fn(q)
            snippets.extend(results[:3])
        except Exception as e:
            logger.warning("Perspective fetch failed for %r: %s", q, e)
            continue

    if not snippets:
        return {
            "prompt": "",
            "snippets_found": 0,
            "topic": topic,
            "instruction": "No snippets found. Search may have failed. "
                           "Fall back to ad-hoc perspective splitting.",
        }

    snippet_text = "\n---\n".join(s[:300] for s in snippets[:9])

    prompt = (
        f'Based on these articles about topics related to "{topic}", '
        f"identify 3-4 distinct expert perspectives that would each contribute "
        f"unique insights to a comprehensive research report.\n\n"
        f"Related article excerpts:\n{snippet_text}\n\n"
        f"For each perspective, return:\n"
        f'1. A specific expert persona (not generic like "technical expert")\n'
        f"2. Their focus area — what aspects they care about most\n"
        f'3. 2-3 specific questions they would ask about "{topic}"\n\n'
        f'Return as JSON array: [{{"persona": str, "focus": str, "questions": [str]}}]'
    )

    return {
        "prompt": prompt,
        "snippets_found": len(snippets),
        "topic": topic,
        "instruction": "Send this prompt to your LLM to get perspectives. "
                       "Assign one perspective per scout.",
    }

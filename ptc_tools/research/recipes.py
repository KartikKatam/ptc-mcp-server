"""Two-pass research pipeline — discover, then extract.

Pass 1: research_discover() — batch search queries, return ranked snippets.
Pass 2: research_extract() — fetch selected sources, extract what the agent wants.

The agent provides judgment between passes. The tool provides mechanics.

Usage:
    from ptc_tools.research.recipes import research_discover, research_extract
    import json

    # Pass 1: Discovery — agent provides queries, gets back snippets
    disc = research_discover(queries=[
        "Pydantic V2 performance benchmarks vs V1",
        "msgspec vs Pydantic V2 serialization speed",
    ])
    print(json.dumps(disc, indent=2))
    # Agent reads snippets, picks sources and extraction targets

    # Pass 2: Extraction — agent picks what to fetch and what to extract
    deep = research_extract(
        sources={
            "pydantic_docs": "https://docs.pydantic.dev/latest/concepts/performance/",
            "benchmark_blog": "https://example.com/pydantic-v2-benchmarks",
        },
        sections=["Performance", "Benchmarks", "Migration"],
        entities=["msgspec", "Pydantic V2", "cattrs"],
    )
    print(json.dumps(deep, indent=2))
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def research_discover(
    queries: list[str],
    *,
    max_results_per_query: int = 10,
    engines: str | None = None,
    time_range: str | None = None,
) -> dict:
    """Pass 1: Batch search queries, return ranked snippets.

    Runs all queries through SearXNG, deduplicates URLs across queries,
    and ranks by cross-query overlap. Returns snippets as primary data —
    the search engine already did relevance filtering.

    Args:
        queries: Search queries to run (agent chooses these).
        max_results_per_query: Max results per query from SearXNG.
        engines: SearXNG engine filter (e.g., "google,duckduckgo").
        time_range: Recency filter (e.g., "month", "year").

    Returns:
        {
            "queries": list[str],
            "results": [
                {
                    "url": str,
                    "title": str,
                    "snippet": str,
                    "query_count": int,      # how many queries returned this URL
                    "queries": list[str],    # which queries matched
                    "best_score": float,     # highest search score
                },
                ...  # sorted by query_count desc, then score desc
            ],
            "stats": {
                "queries_run": int,
                "total_hits": int,
                "unique_urls": int,
                "backend": str,
            },
            "errors": list[str],
        }
    """
    from ptc_tools.research.pipelines import search_and_collect

    result = search_and_collect(
        queries,
        max_per_query=max_results_per_query,
        engines=engines,
        time_range=time_range,
    )

    return {
        "queries": queries,
        "results": result.get("ranked", []),
        "stats": result.get("stats", {}),
        "errors": result.get("errors", []),
    }


def research_extract(
    sources: dict[str, str],
    *,
    sections: list[str] | None = None,
    entities: list[str] | None = None,
    max_concurrent: int = 8,
    skip_paywalls: bool = True,
) -> dict:
    """Pass 2: Fetch selected sources and extract what the agent wants.

    The agent decides which URLs to fetch (from Pass 1 results) and what
    to look for in them. Extraction is structural (section headings, entity
    mentions) — no keyword guessing.

    Args:
        sources: {name: url} mapping. Agent picks these from discovery results.
        sections: Optional heading patterns to extract (e.g., ["Performance",
            "Migration", "Breaking Changes"]). Uses extract_sections() with
            fallback matching.
        entities: Optional entity names to search for across all sources
            (e.g., ["msgspec", "Pydantic V2"]). Uses known_entity_search()
            for cross-source consensus.
        max_concurrent: Max parallel fetches.
        skip_paywalls: Auto-skip known paywall domains.

    Returns:
        {
            "content": {name: str, ...},           # raw extracted text per source
            "sections": {name: {section: str}},    # heading-matched sections (if requested)
            "entities": {                          # entity search results (if requested)
                entity: {
                    "source_count": int,
                    "sources": list[str],
                    "contexts": list[{"source": str, "text": str}],
                    "total_mentions": int,
                },
            },
            "entity_consensus": list[str],         # entities sorted by source_count desc
            "stats": {
                "fetched": int,
                "failed": list[str],
                "skipped_paywall": list[str],
                "total_chars": int,
            },
            "warnings": list[str],
        }
    """
    from ptc_tools.research.pipelines import (
        extract_sections,
        fetch_and_map,
        known_entity_search,
    )

    # --- Fetch ---
    fetch_result = fetch_and_map(
        sources,
        max_concurrent=max_concurrent,
        skip_paywalls=skip_paywalls,
    )
    content_map = fetch_result.get("content", {})

    # --- Section extraction (if requested) ---
    sections_result: dict[str, dict[str, str]] = {}
    if sections:
        # Build patterns dict: section_name → heading regex
        patterns = {s: s for s in sections}
        for name, text in content_map.items():
            if not text:
                continue
            extracted = extract_sections(text, patterns, max_chars=1500)
            sections_result[name] = extracted.get("sections", {})

    # --- Entity search (if requested) ---
    entities_result: dict[str, Any] = {}
    entity_consensus: list[str] = []
    if entities:
        entity_data = known_entity_search(content_map, entities)
        entities_result = entity_data.get("entities", {})
        entity_consensus = entity_data.get("by_consensus", [])

    return {
        "content": content_map,
        "sections": sections_result,
        "entities": entities_result,
        "entity_consensus": entity_consensus,
        "stats": fetch_result.get("stats", {}),
        "warnings": fetch_result.get("warnings", []),
    }

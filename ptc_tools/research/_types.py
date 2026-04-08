"""Shared data structures for research recipes and confidence scoring.

TypedDicts — type-checked at dev time, serialize with json.dumps at runtime.
No Pydantic dependency (not in ptc_tools requirements).
"""

from __future__ import annotations

from typing import TypedDict


class SourceRef(TypedDict):
    """A single source backing a claim."""

    url: str
    title: str
    excerpt: str  # relevant snippet from this source
    search_rank: int  # position in search results (1 = top)
    content_chars: int  # total chars fetched from this source


class ConfidenceSignals(TypedDict):
    """Individual signal components that compose into the final confidence score."""

    corroboration: float  # N sources mentioning claim / total sources
    search_rank: float  # avg normalized rank of supporting sources (1.0 = all top-ranked)
    content_depth: float  # avg chars about claim / max chars across all claims
    freshness: float  # fraction of sources with recent date signals


class ClaimDict(TypedDict):
    """A single research claim with confidence and provenance."""

    text: str
    confidence: float  # 0.0-1.0 weighted composite
    confidence_signals: ConfidenceSignals
    agreement: str  # "unanimous" | "majority" | "disputed" | "single-source"
    sources: list[SourceRef]


class ResearchPacket(TypedDict):
    """Top-level output from recipe functions."""

    query: str
    claims: list[ClaimDict]
    sources_meta: dict  # searched, fetched, paywalled_skipped, total_chars
    comparison_table: str | None
    tokens_in_output: int

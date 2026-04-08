"""Synthesize research findings: dedup, score confidence, build comparisons."""

from __future__ import annotations

import logging
from collections import Counter
from typing import Any

logger = logging.getLogger(__name__)


def dedup_by_url(findings: list[dict]) -> dict:
    """Deduplicate findings by URL. Multi-source overlap increases confidence.

    Args:
        findings: List of dicts, each with at least a "url" or "source_url" field.

    Returns:
        {"unique": list[dict], "overlap_counts": dict[str, int],
         "total": int, "unique_count": int, "duplicates_removed": int}
    """
    seen: dict[str, dict] = {}
    overlap: Counter[str] = Counter()

    for f in findings:
        url = f.get("url", f.get("source_url", ""))
        if not url:
            seen[str(id(f))] = f
            continue
        overlap[url] += 1
        if url not in seen:
            seen[url] = f

    unique = list(seen.values())
    multi_source = {u: c for u, c in overlap.items() if c > 1}

    return {
        "unique": unique,
        "overlap_counts": multi_source,
        "total": len(findings),
        "unique_count": len(unique),
        "duplicates_removed": len(findings) - len(unique),
    }


def dedup_by_content(
    findings: list[dict],
    threshold: int = 80,
    text_key: str = "content",
) -> dict:
    """Fuzzy-deduplicate findings by content similarity using rapidfuzz.

    Complexity: O(n * m) where n=input, m=unique results. For large result
    sets (100+), consider pre-filtering by URL first with dedup_by_url.

    Args:
        findings: List of dicts with text content.
        threshold: Similarity threshold (0-100). Default 80 = 80% similar.
        text_key: Key containing the text to compare.

    Returns:
        {"unique": list[dict], "total": int, "duplicates_removed": int}
    """
    try:
        from rapidfuzz import fuzz
    except ImportError:
        return {
            "unique": findings, "total": len(findings), "duplicates_removed": 0,
            "error": "rapidfuzz not installed, returning undeduped",
        }

    unique: list[dict] = []
    for f in findings:
        text = f.get(text_key, "")
        if not text:
            unique.append(f)
            continue
        # Compare first 500 chars for speed on long texts
        text_sample = text[:500]
        is_dup = any(
            fuzz.ratio(text_sample, u.get(text_key, "")[:500]) >= threshold
            for u in unique
        )
        if not is_dup:
            unique.append(f)

    return {
        "unique": unique,
        "total": len(findings),
        "duplicates_removed": len(findings) - len(unique),
    }


# Source quality hierarchy — tunable defaults.
# Adjust based on domain: these are calibrated for software documentation research.
_SOURCE_BASE_CONFIDENCE: dict[str, float] = {
    "official_docs": 0.9,
    "github_readme": 0.85,
    "github_code": 0.8,
    "tutorial_major": 0.75,  # RealPython, freeCodeCamp, etc.
    "stackoverflow_accepted": 0.7,
    "stackoverflow": 0.6,
    "blog": 0.55,
    "forum": 0.45,
    "unknown": 0.4,
}


def score_confidence(
    source_type: str,
    corroboration_count: int = 1,
    is_version_matched: bool = True,
    source_age_days: int = 0,
) -> dict:
    """Calculate confidence score for a research finding.

    Uses a tunable source quality hierarchy with adjustments for corroboration,
    version match, and source age.

    Args:
        source_type: One of the hierarchy keys (official_docs, github_readme, etc.)
        corroboration_count: How many independent sources agree (1 = uncorroborated).
        is_version_matched: Whether the source matches the requested version.
        source_age_days: Days since source was published/updated.

    Returns:
        {"confidence": float, "reasoning": str, "cap_applied": str|None}
    """
    base = _SOURCE_BASE_CONFIDENCE.get(source_type, 0.4)
    adjustments: list[str] = []

    # Corroboration boost
    if corroboration_count >= 3:
        base = min(base + 0.1, 1.0)
        adjustments.append("+0.1 (3+ sources agree)")
    elif corroboration_count == 1:
        base = min(base, 0.5)
        adjustments.append("capped at 0.5 (single source)")

    # Version mismatch penalty
    if not is_version_matched:
        base *= 0.8
        adjustments.append("*0.8 (version mismatch)")

    # Age penalty for rapidly-evolving topics
    if source_age_days > 365:
        base *= 0.7
        adjustments.append("*0.7 (>1 year old)")
    elif source_age_days > 180:
        base *= 0.85
        adjustments.append("*0.85 (>6 months old)")

    cap = "single uncorroborated source" if corroboration_count == 1 else None
    adj_text = ", ".join(adjustments) if adjustments else "no adjustments"

    return {
        "confidence": round(base, 2),
        "reasoning": f"base={_SOURCE_BASE_CONFIDENCE.get(source_type, 0.4)} ({source_type}), {adj_text}",
        "cap_applied": cap,
    }


def measure_tokens(text: str, model: str = "cl100k_base") -> int:
    """Count tokens in text using tiktoken.

    Use to verify output fits consumer budget before writing research files.

    Falls back to rough estimate (~1.3 tokens per word) if tiktoken unavailable.
    """
    try:
        import tiktoken
        enc = tiktoken.get_encoding(model)
        return len(enc.encode(text))
    except (ImportError, Exception):
        # ~1.3 tokens per word is a reasonable English estimate
        return len(text.split()) * 4 // 3


def build_comparison(
    items: list[dict], columns: list[str] | None = None,
) -> str:
    """Build a markdown comparison table from structured data.

    Args:
        items: List of dicts. If items have a "name" key, it becomes the first
            column. If not, only the specified (or auto-discovered) columns are used.
        columns: Optional list of column names to include. If None, auto-discovers
            from all keys present in items (excluding "name" if it would duplicate).

    Returns:
        Markdown table string.
    """
    if not items:
        return "| (no items to compare) |"

    # Check if items have a "name" key
    has_name = any("name" in item for item in items)

    if columns is None:
        all_keys: set[str] = set()
        for item in items:
            all_keys.update(item.keys())
        # Exclude "name" from auto-discovered columns if we'll show it separately
        if has_name:
            columns = sorted(all_keys - {"name"})
        else:
            columns = sorted(all_keys)
    elif has_name:
        # User provided columns explicitly — remove "name" to avoid duplication
        # since we auto-prepend it as the first column when items have a "name" key
        columns = [c for c in columns if c.lower() != "name"]

    if has_name:
        header = "| Name | " + " | ".join(columns) + " |"
        sep = "|------|" + "|".join(["------"] * len(columns)) + "|"

        rows: list[str] = []
        for item in items:
            name = item.get("name", "\u2014")
            cells = [str(item.get(c, "\u2014")) for c in columns]
            rows.append(f"| {name} | " + " | ".join(cells) + " |")
    else:
        header = "| " + " | ".join(columns) + " |"
        sep = "|" + "|".join(["------"] * len(columns)) + "|"

        rows = []
        for item in items:
            cells = [str(item.get(c, "\u2014")) for c in columns]
            rows.append("| " + " | ".join(cells) + " |")

    return "\n".join([header, sep, *rows])

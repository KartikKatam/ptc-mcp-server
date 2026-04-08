"""Claim-level confidence scoring from pipeline signals.

Pure functions. No I/O. All signals derived from data already returned by
pipeline functions (search ranks, content lengths, URL patterns).

Scoring model:
    confidence = w_corr * corroboration + w_rank * search_rank
               + w_depth * content_depth + w_fresh * freshness

    Single-source claims are capped at 0.5 regardless of other signals.
    Contradictions force agreement to "disputed".
"""

from __future__ import annotations

import re

from ptc_tools.research._types import ConfidenceSignals


# Year patterns for zero-cost freshness heuristic
_RECENT_YEAR_RE = re.compile(r"(?:20(?:2[5-9]|[3-9]\d))")


def score_claim(
    claim_text: str,
    supporting_sources: list[dict],
    total_sources_fetched: int,
    *,
    weights: tuple[float, ...] = (0.35, 0.25, 0.20, 0.20),
    has_contradictions: bool = False,
) -> tuple[float, ConfidenceSignals, str]:
    """Score a single claim. Returns (confidence, signals, agreement_level).

    Args:
        claim_text: The claim text (unused in scoring, included for API symmetry).
        supporting_sources: List of dicts with keys: url, title, rank, content_chars.
        total_sources_fetched: Total sources fetched across the entire research session.
        weights: (corroboration, search_rank, content_depth, freshness). Must sum to ~1.0.
        has_contradictions: Whether any source contradicts this claim.

    Returns:
        Tuple of (confidence_score, signal_breakdown, agreement_label).
    """
    if len(weights) != 4:
        raise ValueError(f"weights must have 4 elements, got {len(weights)}")
    w_sum = sum(weights)
    if abs(w_sum - 1.0) > 0.01:
        raise ValueError(f"weights must sum to ~1.0, got {w_sum:.3f}")

    n_supporting = len(supporting_sources)

    # Compute max content_chars across all sources for depth normalization
    max_chars = max(
        (s.get("content_chars", 0) for s in supporting_sources),
        default=1,
    )

    corr = _corroboration_score(n_supporting, total_sources_fetched)
    rank = _search_rank_score(supporting_sources)
    depth = _content_depth_score(supporting_sources, max_chars)
    fresh = _freshness_score(supporting_sources)

    signals = ConfidenceSignals(
        corroboration=round(corr, 3),
        search_rank=round(rank, 3),
        content_depth=round(depth, 3),
        freshness=round(fresh, 3),
    )

    w_corr, w_rank, w_depth, w_fresh = weights
    raw = w_corr * corr + w_rank * rank + w_depth * depth + w_fresh * fresh

    # Single-source cap: never trust a lone source above 0.5
    if n_supporting <= 1:
        raw = min(raw, 0.5)

    agreement = classify_agreement(n_supporting, total_sources_fetched, has_contradictions)

    return round(raw, 3), signals, agreement


def _corroboration_score(n_supporting: int, n_total: int) -> float:
    """N sources mentioning this claim / total sources fetched."""
    if n_total <= 0:
        return 0.0
    return min(n_supporting / n_total, 1.0)


def _search_rank_score(sources: list[dict]) -> float:
    """Avg normalized rank. Rank 1 of 10 → 1.0, rank 10 of 10 → 0.1.

    Normalization: (max_rank - rank + 1) / max_rank.
    Missing rank defaults to max_rank (worst position).
    """
    if not sources:
        return 0.0
    max_rank = max(s.get("rank", 10) for s in sources)
    if max_rank <= 0:
        max_rank = 10
    scores = []
    for s in sources:
        rank = s.get("rank", max_rank)
        scores.append((max_rank - rank + 1) / max_rank)
    return sum(scores) / len(scores)


def _content_depth_score(sources: list[dict], max_chars: int) -> float:
    """Avg content_chars of supporting sources / max content_chars across all sources."""
    if not sources or max_chars <= 0:
        return 0.0
    avg_chars = sum(s.get("content_chars", 0) for s in sources) / len(sources)
    return min(avg_chars / max_chars, 1.0)


def _freshness_score(sources: list[dict]) -> float:
    """Fraction of source URLs/titles containing recent year patterns (2025+).

    Zero-cost heuristic — no HTTP calls. Falls back to 0.5 if no date patterns
    found in any source (unknown age ≠ stale).
    """
    if not sources:
        return 0.5

    has_any_year = False
    recent_count = 0
    for s in sources:
        text = f"{s.get('url', '')} {s.get('title', '')}"
        # Check for any year pattern
        if re.search(r"20\d{2}", text):
            has_any_year = True
            if _RECENT_YEAR_RE.search(text):
                recent_count += 1

    if not has_any_year:
        return 0.5  # No date signals → neutral

    return recent_count / len(sources)


def classify_agreement(
    n_supporting: int,
    n_total: int,
    has_contradictions: bool = False,
) -> str:
    """Classify claim agreement level.

    Returns:
        "unanimous" — all sources agree
        "majority" — >50% agree
        "disputed" — contradictions detected
        "single-source" — only one source
    """
    if has_contradictions:
        return "disputed"
    if n_supporting <= 1:
        return "single-source"
    if n_total > 0 and n_supporting >= n_total:
        return "unanimous"
    if n_total > 0 and n_supporting / n_total > 0.5:
        return "majority"
    return "disputed"


def cluster_sentences_to_claims(
    sentences: list[dict],
    similarity_threshold: int = 75,
) -> list[dict]:
    """Group near-duplicate sentences into claims via rapidfuzz clustering.

    Uses greedy single-linkage: iterate sentences by keyword_count desc,
    assign each to the first existing cluster that exceeds the threshold,
    or create a new cluster.

    Args:
        sentences: List of dicts from extract_sentences, each with at least
            "text" and optionally "source", "keywords", "keyword_count".
        similarity_threshold: rapidfuzz ratio threshold (0-100).

    Returns:
        List of claim dicts: [
            {
                "text": str,           # best representative (highest keyword_count)
                "source_urls": list,   # all contributing source labels
                "sentence_count": int, # how many sentences merged
                "keywords": list,      # union of all keywords
            }
        ]
    """
    try:
        from rapidfuzz import fuzz
    except ImportError:
        # Fallback: each sentence is its own claim
        return [
            {
                "text": s.get("text", ""),
                "source_urls": [s.get("source", "")] if s.get("source") else [],
                "sentence_count": 1,
                "keywords": s.get("keywords", []),
            }
            for s in sentences
        ]

    # Sort by keyword_count desc so best representatives come first
    sorted_sents = sorted(
        sentences, key=lambda x: x.get("keyword_count", 0), reverse=True,
    )

    clusters: list[dict] = []
    for sent in sorted_sents:
        text = sent.get("text", "")
        matched_cluster = None

        for cluster in clusters:
            if fuzz.ratio(text[:200], cluster["text"][:200]) >= similarity_threshold:
                matched_cluster = cluster
                break

        if matched_cluster is not None:
            matched_cluster["sentence_count"] += 1
            source = sent.get("source", "")
            if source and source not in matched_cluster["source_urls"]:
                matched_cluster["source_urls"].append(source)
            # Union keywords
            for kw in sent.get("keywords", []):
                if kw not in matched_cluster["keywords"]:
                    matched_cluster["keywords"].append(kw)
        else:
            clusters.append({
                "text": text,
                "source_urls": [sent.get("source", "")] if sent.get("source") else [],
                "sentence_count": 1,
                "keywords": list(sent.get("keywords", [])),
            })

    return clusters

"""Higher-level research pipelines composed from ptc_tools.research primitives.

These encode recurring multi-step patterns that agents would otherwise
rewrite from scratch each time. Each function handles validation gates,
common gotchas (URL redirects, inconsistent page formatting), and
produces structured output ready for print().

Design principle: agents provide JUDGMENT (which URLs, what categories,
what entities to look for). Pipelines provide MECHANICS (fetch, parse,
validate, compress). Neither side does the other's job.

Two-phase contract:
    Phase 1 — DISCOVERY: Agent uses WebSearch to find entity names + URLs.
    Phase 2 — EXTRACTION: Agent hands those to pipeline functions here.

Usage:
    from ptc_tools.research.pipelines import (
        fetch_and_map, extract_sentences, extract_paragraphs,
        known_entity_search, categorize, parse_releases,
    )
"""

from __future__ import annotations

import logging
import re
from typing import Any

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# search_and_collect — batch queries with auto-dedup
# ---------------------------------------------------------------------------

def search_and_collect(
    queries: list[str],
    max_per_query: int = 10,
    *,
    engines: str | None = None,
    time_range: str | None = None,
) -> dict:
    """Run multiple search queries and collect deduplicated URL results.

    Batches queries through web_search(), deduplicates URLs across all
    queries, and tracks which queries each URL appeared in.

    Args:
        queries: List of search query strings.
        max_per_query: Max results per query.
        engines: SearXNG engine filter (passed through to web_search).
        time_range: Recency filter (passed through to web_search).

    Returns:
        {
            "urls": {url: {"title": str, "snippet": str, "queries": list[str],
                           "query_count": int, "best_score": float}},
            "ranked": list[dict],     # urls sorted by query_count desc
            "stats": {"queries_run": int, "total_hits": int,
                      "unique_urls": int, "backend": str},
            "errors": list[str],
        }
    """
    from ptc_tools.research.search import web_search

    url_map: dict[str, dict] = {}
    errors: list[str] = []
    backend = "unknown"

    for query in queries:
        result = web_search(
            query, max_results=max_per_query,
            engines=engines, time_range=time_range,
        )
        backend = result.get("backend", backend)

        if result.get("error"):
            errors.append(f"[{query[:50]}] {result['error']}")
            continue

        for r in result.get("results", []):
            url = r.get("url", "")
            if not url:
                continue

            if url in url_map:
                url_map[url]["queries"].append(query)
                url_map[url]["query_count"] += 1
                url_map[url]["best_score"] = max(
                    url_map[url]["best_score"], r.get("score", 0.0)
                )
            else:
                url_map[url] = {
                    "title": r.get("title", ""),
                    "snippet": r.get("content", ""),
                    "queries": [query],
                    "query_count": 1,
                    "best_score": r.get("score", 0.0),
                    "url": url,
                }

    # Rank by cross-query overlap, then by score
    ranked = sorted(
        url_map.values(),
        key=lambda x: (x["query_count"], x["best_score"]),
        reverse=True,
    )

    return {
        "urls": url_map,
        "ranked": ranked,
        "stats": {
            "queries_run": len(queries),
            "total_hits": sum(len(v["queries"]) for v in url_map.values()),
            "unique_urls": len(url_map),
            "backend": backend,
        },
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# fetch_and_map — named parallel fetch with redirect-aware mapping
# ---------------------------------------------------------------------------

def fetch_and_map(
    sources: dict[str, str],
    max_concurrent: int = 8,
    timeout: int = 20,
    min_content_length: int = 100,
    *,
    skip_paywalls: bool = True,
    head_probe: bool = False,
) -> dict:
    """Fetch URLs in parallel and map results back to user-provided names.

    Pre-filters paywalled sources before fetching to avoid wasted requests.
    Handles URL redirects by matching on path suffix rather than full URL.

    Args:
        sources: Mapping of {name: url}. Names are your labels for each source.
        max_concurrent: Max simultaneous connections.
        timeout: Per-request timeout in seconds.
        min_content_length: Content shorter than this triggers a warning.
        skip_paywalls: If True, auto-skip known paywall domains (zero-cost
            blocklist check). Default True.
        head_probe: If True, send HEAD requests to unknown domains before
            full fetch to detect paywalls (~50-100ms per URL, runs in parallel
            with fetches). Default False — enable for untrusted URL lists.

    Returns:
        {
            "content": {name: str, ...},       # extracted text per source
            "stats": {"fetched": int, "failed": list[str],
                      "skipped_paywall": list[str], "total_chars": int},
            "warnings": list[str],
        }
    """
    from ptc_tools.research.fetch import (
        fetch_parallel,
        head_probe as _head_probe,
        is_paywalled,
    )

    # Pre-filter: skip known paywall domains
    skipped_paywall: list[str] = []
    filtered_sources: dict[str, str] = {}
    for name, url in sources.items():
        if skip_paywalls and is_paywalled(url):
            skipped_paywall.append(name)
            continue
        filtered_sources[name] = url

    # Optional HEAD probe for remaining URLs
    if head_probe and filtered_sources:
        probed_sources: dict[str, str] = {}
        for name, url in filtered_sources.items():
            probe = _head_probe(url, timeout=3.0)
            if probe.get("likely_paywalled"):
                skipped_paywall.append(name)
                logger.info("HEAD probe: %s likely paywalled (%s)", name, probe["reason"])
            else:
                probed_sources[name] = url
        filtered_sources = probed_sources

    urls = list(filtered_sources.values())
    raw = fetch_parallel(urls, max_concurrent=max_concurrent, timeout=timeout) if urls else []

    # Build URL→result index keyed on final (potentially redirected) URL
    result_by_url: dict[str, dict] = {}
    for r in raw:
        result_by_url[r.get("url", "")] = r

    content: dict[str, str] = {}
    warnings: list[str] = []

    # Add empty content for skipped paywall sources
    for name in skipped_paywall:
        content[name] = ""
        warnings.append(f"PAYWALL_SKIP: {name} ({sources[name]}) — known paywall domain")

    for name, original_url in filtered_sources.items():
        # Try exact match first
        matched = result_by_url.get(original_url)

        # Fallback: match on path suffix (handles redirects)
        if not matched:
            suffix = original_url.rstrip("/").split("/")[-1]
            for result_url, result in result_by_url.items():
                if suffix and suffix in result_url:
                    matched = result
                    break

        if not matched:
            warnings.append(f"FETCH_MISS: {name} ({original_url}) — no matching result")
            content[name] = ""
            continue

        if matched.get("error"):
            warnings.append(f"FETCH_ERROR: {name} — {matched['error']}")
            content[name] = ""
            continue

        text = matched.get("content", "")
        if len(text) < min_content_length:
            warnings.append(
                f"LOW_CONTENT: {name} — {len(text)} chars (min {min_content_length})"
            )

        content[name] = text

    failed = [name for name, text in content.items()
              if not text and name not in skipped_paywall]
    total_chars = sum(len(t) for t in content.values())

    return {
        "content": content,
        "stats": {
            "fetched": len(content) - len(failed) - len(skipped_paywall),
            "failed": failed,
            "skipped_paywall": skipped_paywall,
            "total": len(sources),
            "total_chars": total_chars,
        },
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# extract_sentences — keyword-filtered sentence extraction with built-in dedup
# ---------------------------------------------------------------------------

def extract_sentences(
    text: str,
    keywords: list[str],
    *,
    min_length: int = 30,
    max_length: int = 300,
    dedup_threshold: int = 70,
    source_label: str = "",
) -> list[dict]:
    """Extract sentences containing keywords, ranked by keyword density.

    Splits text into sentences, filters by keyword presence, deduplicates
    with rapidfuzz, and returns structured results sorted by relevance.

    Best for: extracting advice, tips, practices, or factual claims from
    article-style content where information is sentence-level.

    Args:
        text: Source text (markdown or plain text).
        keywords: List of keywords to filter by. Case-insensitive matching.
        min_length: Minimum sentence length in characters.
        max_length: Maximum sentence length in characters.
        dedup_threshold: rapidfuzz similarity threshold (0-100). Higher = stricter.
        source_label: Optional label to tag results with their source.

    Returns:
        List of {"text": str, "keywords": list[str], "keyword_count": int,
                 "source": str} sorted by keyword_count descending, deduplicated.
    """
    # Split on sentence boundaries (period, exclamation, question, newline)
    sentences = re.split(r"[.!?\n]", text)

    results: list[dict] = []
    for sent in sentences:
        sent = sent.strip()
        if len(sent) < min_length or len(sent) > max_length:
            continue

        matched_kws = [
            kw for kw in keywords if kw.lower() in sent.lower()
        ]
        if not matched_kws:
            continue

        results.append({
            "text": sent,
            "keywords": matched_kws,
            "keyword_count": len(matched_kws),
            "source": source_label,
        })

    # Sort by keyword density (most relevant first)
    results.sort(key=lambda x: x["keyword_count"], reverse=True)

    # Deduplicate with rapidfuzz
    try:
        from rapidfuzz import fuzz

        unique: list[dict] = []
        for r in results:
            if all(
                fuzz.ratio(r["text"], u["text"]) < dedup_threshold
                for u in unique
            ):
                unique.append(r)
        return unique
    except ImportError:
        logger.warning("rapidfuzz not installed, skipping dedup")
        return results


# ---------------------------------------------------------------------------
# extract_paragraphs — keyword-filtered paragraph extraction
# ---------------------------------------------------------------------------

def extract_paragraphs(
    text: str,
    keywords: list[str],
    *,
    context_chars: int = 500,
    max_results: int = 20,
    source_label: str = "",
) -> list[dict]:
    """Extract paragraphs containing keywords with surrounding context.

    Unlike extract_sentences, preserves multi-sentence blocks — better for
    setup instructions, code examples, and explanations that span lines.

    Splits on double-newline (paragraph boundaries in markdown), then
    returns paragraphs containing any keyword with ±context_chars.

    Args:
        text: Source text (markdown or plain text).
        keywords: Keywords to search for. Case-insensitive.
        context_chars: Max characters to include per extracted paragraph.
        max_results: Cap on number of paragraphs returned.
        source_label: Optional source tag.

    Returns:
        List of {"text": str, "keywords": list[str], "keyword_count": int,
                 "source": str, "offset": int}
    """
    # Split on paragraph boundaries (double newline, or markdown heading)
    paragraphs = re.split(r"\n\s*\n|\n(?=#{1,3}\s)", text)

    results: list[dict] = []
    offset = 0

    for para in paragraphs:
        para_stripped = para.strip()
        if not para_stripped:
            offset += len(para)
            continue

        matched_kws = [
            kw for kw in keywords if kw.lower() in para_stripped.lower()
        ]
        if matched_kws:
            results.append({
                "text": para_stripped[:context_chars],
                "keywords": matched_kws,
                "keyword_count": len(matched_kws),
                "source": source_label,
                "offset": offset,
            })

        offset += len(para)

    # Sort by keyword density
    results.sort(key=lambda x: x["keyword_count"], reverse=True)
    return results[:max_results]


# ---------------------------------------------------------------------------
# known_entity_search — search for known names across fetched content
# ---------------------------------------------------------------------------

def known_entity_search(
    content: dict[str, str],
    entities: list[str],
    *,
    context_chars: int = 200,
    case_sensitive: bool = False,
) -> dict:
    """Search for known entity names across multiple fetched sources.

    The most reliable extraction pattern for multi-source research.
    Use WebSearch to discover entity names first, then pass them here
    with fetched content for precise cross-referencing.

    Why this works: WebSearch already did the hard NLP work of identifying
    entities. This function just does targeted lookup (ctrl-F equivalent)
    across all sources, counts consensus, and extracts surrounding context.

    Args:
        content: {source_name: text} mapping from fetch_and_map().
        entities: List of entity names to search for.
        context_chars: Characters of surrounding context to extract per mention.
        case_sensitive: Whether to match case-sensitively.

    Returns:
        {
            "entities": {
                entity_name: {
                    "source_count": int,
                    "sources": list[str],
                    "contexts": list[{"source": str, "text": str}],
                    "total_mentions": int,
                },
                ...
            },
            "by_consensus": list[str],  # entity names sorted by source_count desc
            "stats": {"entities_searched": int, "entities_found": int,
                      "entities_missing": list[str]},
        }
    """
    results: dict[str, dict] = {}

    for entity in entities:
        flags = 0 if case_sensitive else re.IGNORECASE
        # Allow hyphens/underscores between words (e.g., "domain randomization"
        # matches "domain-randomization" and "domain_randomization")
        escaped = re.escape(entity)
        flexible = escaped.replace(r"\ ", r"[\s\-_]+")
        pattern = re.compile(rf"\b{flexible}\b", flags)

        entity_data: dict[str, Any] = {
            "source_count": 0,
            "sources": [],
            "contexts": [],
            "total_mentions": 0,
        }

        for source_name, text in content.items():
            matches = list(pattern.finditer(text))
            if not matches:
                continue

            entity_data["source_count"] += 1
            entity_data["sources"].append(source_name)
            entity_data["total_mentions"] += len(matches)

            # Extract context around first mention
            match = matches[0]
            start = max(0, match.start() - context_chars // 4)
            end = min(len(text), match.end() + context_chars)
            ctx = re.sub(r"\s+", " ", text[start:end]).strip()

            entity_data["contexts"].append({
                "source": source_name,
                "text": ctx,
            })

        results[entity] = entity_data

    # Sort entities by consensus (most sources first)
    by_consensus = sorted(
        results.keys(), key=lambda e: results[e]["source_count"], reverse=True
    )
    # Also provide the full sorted list with entity data included
    ranked = [
        {"name": e, **results[e]}
        for e in by_consensus
        if results[e]["source_count"] > 0
    ]
    found = [e for e in entities if results[e]["source_count"] > 0]
    missing = [e for e in entities if results[e]["source_count"] == 0]

    return {
        "entities": results,
        "by_consensus": by_consensus,
        "ranked": ranked,
        "stats": {
            "entities_searched": len(entities),
            "entities_found": len(found),
            "entities_missing": missing,
        },
    }


# ---------------------------------------------------------------------------
# categorize — keyword-based bucketing with validation gates
# ---------------------------------------------------------------------------

def categorize(
    items: list[dict] | list[str],
    keyword_dict: dict[str, list[str]],
    *,
    text_key: str = "text",
    warn_threshold: float = 0.25,
    fuzzy: bool = False,
    fuzzy_threshold: int = 70,
) -> dict:
    """Categorize items into keyword-defined buckets with validation.

    Assigns each item to the FIRST matching category. Items that match
    no category go into the "uncategorized" bucket. Warns if too many
    items are uncategorized (indicates keyword dict has gaps).

    Accepts list[str] for convenience — strings are auto-wrapped to
    [{"text": s}] before processing.

    Args:
        items: List of dicts (each with a text field) or list of strings.
        keyword_dict: {category_name: [keyword, ...]}. Order matters —
            first matching category wins.
        text_key: Key in each item dict containing the text to match.
        warn_threshold: Warn if uncategorized fraction exceeds this (0-1).
        fuzzy: If True, use rapidfuzz partial matching as fallback for
            items that don't match any keyword exactly.
        fuzzy_threshold: Minimum rapidfuzz score for fuzzy matching.

    Returns:
        {
            "categorized": {category: list[dict], ...},
            "uncategorized": list[dict],
            "stats": {"total": int, "categorized_count": int,
                      "uncategorized_count": int, "coverage_pct": float},
            "warnings": list[str],
        }
    """
    # Auto-wrap strings to dicts
    if items and isinstance(items[0], str):
        items = [{text_key: s} for s in items]  # type: ignore[misc]
    categorized: dict[str, list[dict]] = {cat: [] for cat in keyword_dict}
    uncategorized: list[dict] = []
    warnings: list[str] = []

    fuzz_mod = None
    if fuzzy:
        try:
            from rapidfuzz import fuzz as _fuzz
            fuzz_mod = _fuzz
        except ImportError:
            warnings.append("rapidfuzz not installed, fuzzy matching disabled")

    for item in items:
        text = item.get(text_key, "").lower()
        matched = False

        # Exact keyword matching (first match wins)
        for cat, keywords in keyword_dict.items():
            if any(kw.lower() in text for kw in keywords):
                categorized[cat].append(item)
                matched = True
                break

        # Fuzzy fallback
        if not matched and fuzz_mod is not None:
            best_cat = None
            best_score = 0
            for cat, keywords in keyword_dict.items():
                for kw in keywords:
                    score = fuzz_mod.partial_ratio(kw.lower(), text)
                    if score > best_score and score >= fuzzy_threshold:
                        best_score = score
                        best_cat = cat

            if best_cat is not None:
                categorized[best_cat].append(item)
                matched = True

        if not matched:
            uncategorized.append(item)

    total = len(items)
    uncat_count = len(uncategorized)
    cat_count = total - uncat_count
    coverage = cat_count / total if total > 0 else 1.0

    if total > 0 and (uncat_count / total) > warn_threshold:
        warnings.append(
            f"HIGH_UNCATEGORIZED: {uncat_count}/{total} items "
            f"({uncat_count/total:.0%}) didn't match any category. "
            f"Keyword dict may have gaps."
        )
        # Include sample of uncategorized for debugging
        sample = uncategorized[:5]
        for s in sample:
            text_preview = s.get(text_key, "")[:80]
            warnings.append(f"  SAMPLE: {text_preview}")

    return {
        "categorized": categorized,
        "uncategorized": uncategorized,
        "stats": {
            "total": total,
            "categorized_count": cat_count,
            "uncategorized_count": uncat_count,
            "coverage_pct": round(coverage * 100, 1),
        },
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# parse_releases — structured changelog parsing
# ---------------------------------------------------------------------------

def parse_releases(
    text: str,
    fmt: str = "github",
) -> dict:
    """Parse changelog/release text into structured version objects.

    Supports GitHub Releases page format and Keep-a-Changelog format.
    Extracts Added/Fixed/Improved/Changed/Removed/Security/Deprecated
    categories from each version block.

    Args:
        text: Markdown text of the releases/changelog page.
        fmt: Parser format. "github" (default) or "keepachangelog".

    Returns:
        {
            "releases": [
                {
                    "version": str,
                    "added": list[str],
                    "fixed": list[str],
                    "improved": list[str],
                    "changed": list[str],
                    "removed": list[str],
                    "security": list[str],
                    "deprecated": list[str],
                },
                ...
            ],
            "stats": {"versions_parsed": int, "total_items": int},
            "warnings": list[str],
        }
    """
    warnings: list[str] = []

    if fmt == "github":
        releases = _parse_github_releases(text)
    elif fmt == "keepachangelog":
        releases = _parse_keepachangelog(text)
    else:
        warnings.append(f"Unknown format {fmt!r}, falling back to github")
        releases = _parse_github_releases(text)

    total_items = sum(
        len(r.get("added", [])) + len(r.get("fixed", [])) +
        len(r.get("improved", [])) + len(r.get("changed", []))
        for r in releases
    )

    if len(releases) < 3:
        warnings.append(
            f"LOW_YIELD: Only {len(releases)} versions parsed. "
            f"The page structure may not match the '{fmt}' parser."
        )

    return {
        "releases": releases,
        "stats": {"versions_parsed": len(releases), "total_items": total_items},
        "warnings": warnings,
    }


def _clean_bullets(items: list[str]) -> list[str]:
    """Strip backticks, leading/trailing whitespace, and stray dashes."""
    cleaned = []
    for item in items:
        s = re.sub(r"`([^`]*)`", r"\1", item)  # strip backticks
        s = s.strip().rstrip("-").strip()
        if s:
            cleaned.append(s)
    return cleaned


def _parse_github_releases(text: str) -> list[dict]:
    """Parse GitHub Releases page markdown.

    Expected structure:
        ## vX.Y.Z
        ## What's changed
        - Added foo
        - Fixed bar
        - Improved baz
    """
    version_blocks = re.split(r"## (v\d+\.\d+\.\d+)", text)

    releases = []
    i = 1
    while i < len(version_blocks) - 1:
        version = version_blocks[i]
        body = version_blocks[i + 1]

        release = {
            "version": version,
            "added": _clean_bullets(re.findall(r"Added\s+(.+?)(?:\n|$)", body)),
            "fixed": _clean_bullets(re.findall(r"Fixed\s+(.+?)(?:\n|$)", body)),
            "improved": _clean_bullets(re.findall(r"Improved\s+(.+?)(?:\n|$)", body)),
            "changed": _clean_bullets(
                re.findall(r"(?:Changed|Renamed)\s+(.+?)(?:\n|$)", body)
            ),
            "removed": _clean_bullets(re.findall(r"Removed\s+(.+?)(?:\n|$)", body)),
            "security": _clean_bullets(
                re.findall(r"\*\*Security:\*\*\s*(.+?)(?:\n|$)", body)
            ),
            "deprecated": _clean_bullets(
                re.findall(r"Deprecated\s+(.+?)(?:\n|$)", body)
            ),
        }
        releases.append(release)
        i += 2

    return releases


def _parse_keepachangelog(text: str) -> list[dict]:
    """Parse Keep a Changelog format.

    Expected structure:
        ## [X.Y.Z] - YYYY-MM-DD
        ### Added
        - foo
        ### Fixed
        - bar
    """
    version_blocks = re.split(
        r"## \[(\d+\.\d+\.\d+)\]", text
    )

    category_map = {
        "added": "added",
        "changed": "changed",
        "deprecated": "deprecated",
        "removed": "removed",
        "fixed": "fixed",
        "security": "security",
    }

    releases = []
    i = 1
    while i < len(version_blocks) - 1:
        version = version_blocks[i]
        body = version_blocks[i + 1]

        release: dict[str, Any] = {
            "version": f"v{version}",
            "added": [],
            "fixed": [],
            "improved": [],
            "changed": [],
            "removed": [],
            "security": [],
            "deprecated": [],
        }

        # Split body into ### sections
        sections = re.split(r"###\s+(\w+)", body)
        j = 1
        while j < len(sections) - 1:
            heading = sections[j].strip().lower()
            content = sections[j + 1]
            key = category_map.get(heading)
            if key:
                bullets = re.findall(r"-\s+(.+?)(?:\n|$)", content)
                release[key] = _clean_bullets(bullets)
            j += 2

        releases.append(release)
        i += 2

    return releases


# ---------------------------------------------------------------------------
# extract_sections — heading-based section extraction with fallback
# ---------------------------------------------------------------------------

def extract_sections(
    text: str,
    patterns: dict[str, str],
    *,
    max_chars: int = 800,
    fallback: bool = True,
) -> dict:
    """Extract sections from markdown by heading regex patterns.

    Tries exact match first, then case-insensitive, then first ## after
    keyword if fallback is enabled. Reports which patterns matched and
    which fell through.

    Args:
        text: Markdown text to extract from.
        patterns: {name: heading_regex_pattern, ...}
        max_chars: Maximum characters per extracted section.
        fallback: If True, try progressively looser matching.

    Returns:
        {
            "sections": {name: str, ...},
            "matched": list[str],       # names that found content
            "missed": list[str],        # names that returned empty
            "warnings": list[str],
        }
    """
    sections: dict[str, str] = {}
    matched: list[str] = []
    missed: list[str] = []
    warnings: list[str] = []

    for name, pattern in patterns.items():
        result = _extract_one_section(text, pattern, max_chars, fallback)
        sections[name] = result

        if result:
            matched.append(name)
        else:
            missed.append(name)
            warnings.append(f"SECTION_MISS: {name!r} (pattern: {pattern!r})")

    return {
        "sections": sections,
        "matched": matched,
        "missed": missed,
        "warnings": warnings,
    }


def _extract_one_section(
    text: str, pattern: str, max_chars: int, fallback: bool,
) -> str:
    """Try to extract a section with progressive fallback."""

    # Attempt 1: Exact regex match
    match = re.search(pattern, text)
    if match:
        return _section_from_match(text, match, max_chars)

    if not fallback:
        return ""

    # Attempt 2: Case-insensitive
    match = re.search(pattern, text, re.IGNORECASE)
    if match:
        return _section_from_match(text, match, max_chars)

    # Attempt 3: Find first ## heading containing any word from the pattern
    # Strip regex metacharacters to get plain keywords
    keywords = re.sub(r"[\\.*+?^${}()|[\]]", " ", pattern).split()
    keywords = [k for k in keywords if len(k) > 2]

    for kw in keywords:
        heading_match = re.search(
            rf"(##[#]*\s+[^\n]*{re.escape(kw)}[^\n]*)", text, re.IGNORECASE
        )
        if heading_match:
            return _section_from_match(text, heading_match, max_chars)

    return ""


def _section_from_match(text: str, match: re.Match, max_chars: int) -> str:
    """Extract from match position to next heading or max_chars."""
    start = match.start()
    # Find next heading of same or higher level
    next_heading = re.search(r"\n##(?!#)", text[start + 10:])
    if next_heading:
        end = start + 10 + next_heading.start()
    else:
        end = start + max_chars

    return text[start : min(end, start + max_chars)].strip()

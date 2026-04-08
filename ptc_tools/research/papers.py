"""Academic paper search — arxiv + Semantic Scholar + unified search.

Parallels search.py: multiple backends, unified return schema, auto-routing.

Backends:
    arxiv       — Free, no key. Rate limited to 1 req/3s (auto-enforced).
    Semantic Scholar — Free tier, no key required. Optional S2_API_KEY for
                       higher rate limits (1 rps default, up to 100 rps on request).

Environment variables:
    S2_API_KEY  — Semantic Scholar API key (optional, for higher rate limits).
                  Also checks SEMANTIC_SCHOLAR_API_KEY as fallback.
"""

from __future__ import annotations

import logging
import os
import re
import threading
import time
from typing import Any

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Unified PaperResult schema (all backends normalize to this)
# ---------------------------------------------------------------------------
# {
#     "paper_id": str,          # "arxiv:2301.00001" or "s2:abc123"
#     "arxiv_id": str | None,
#     "s2_id": str | None,
#     "title": str,
#     "authors": list[str],
#     "abstract": str,
#     "year": int | None,
#     "venue": str | None,
#     "url": str,               # best URL (arxiv abs page preferred)
#     "pdf_url": str | None,
#     "citation_count": int | None,
#     "categories": list[str],  # arxiv categories or S2 fields of study
#     "source": str,            # "arxiv" | "semantic_scholar" | "merged"
# }

# ---------------------------------------------------------------------------
# arxiv rate limiting
# ---------------------------------------------------------------------------
_arxiv_last_call: float = 0.0
_arxiv_lock = threading.Lock()
_ARXIV_DELAY = 3.0  # seconds between calls (arxiv ToU)


def _arxiv_rate_limit() -> None:
    """Enforce minimum delay between arxiv API calls. Thread-safe.

    Sleeps until at least _ARXIV_DELAY has passed since the last call
    *completed* (not started). This accounts for API latency.
    """
    global _arxiv_last_call  # noqa: PLW0603
    with _arxiv_lock:
        now = time.monotonic()
        wait = _ARXIV_DELAY - (now - _arxiv_last_call)
        if wait > 0:
            time.sleep(wait)


def _arxiv_mark_done() -> None:
    """Record that an arxiv API call just completed. Called after the request."""
    global _arxiv_last_call  # noqa: PLW0603
    _arxiv_last_call = time.monotonic()


# ---------------------------------------------------------------------------
# Semantic Scholar helpers
# ---------------------------------------------------------------------------
_S2_BASE = "https://api.semanticscholar.org/graph/v1"
_S2_RECOMMEND_BASE = "https://api.semanticscholar.org/recommendations/v1"
# Fields we request from S2 — balances richness vs response size
_S2_PAPER_FIELDS = (
    "paperId,externalIds,title,abstract,year,venue,citationCount,"
    "fieldsOfStudy,authors,openAccessPdf,url"
)


def _s2_headers() -> dict[str, str]:
    """Return S2 auth headers if API key is available."""
    key = os.environ.get("S2_API_KEY") or os.environ.get("SEMANTIC_SCHOLAR_API_KEY")
    if key:
        return {"x-api-key": key}
    return {}


def _s2_get(url: str, params: dict | None = None, timeout: int = 15) -> dict:
    """GET request to S2 API with retry on 429/5xx."""
    try:
        import httpx
        from tenacity import (
            retry,
            retry_if_exception_type,
            stop_after_attempt,
            wait_exponential,
        )
    except ImportError as e:
        return {"error": f"Missing dependency: {e}"}

    @retry(
        wait=wait_exponential(multiplier=1, min=2, max=30),
        stop=stop_after_attempt(4),
        retry=retry_if_exception_type(
            (httpx.HTTPStatusError, httpx.ConnectError, httpx.ReadTimeout)
        ),
    )
    def _do() -> httpx.Response:
        resp = httpx.get(
            url,
            params=params,
            headers={**_s2_headers(), "Accept": "application/json"},
            timeout=timeout,
        )
        # Retry on 429 (rate limit) and 5xx (server errors)
        if resp.status_code == 429 or resp.status_code >= 500:
            resp.raise_for_status()
        return resp

    try:
        resp = _do()
        if resp.status_code != 200:
            return {"error": f"S2 API returned {resp.status_code}: {resp.text[:200]}"}
        return resp.json()
    except Exception as e:
        return {"error": str(e)}


# ---------------------------------------------------------------------------
# Normalizers
# ---------------------------------------------------------------------------
def _normalize_arxiv_result(result: Any) -> dict:
    """Convert an arxiv.Result object to PaperResult dict."""
    arxiv_id = result.entry_id.split("/abs/")[-1] if result.entry_id else None
    # Strip version suffix (e.g., "2301.00001v2" → "2301.00001")
    if arxiv_id:
        arxiv_id = re.sub(r"v\d+$", "", arxiv_id)

    return {
        "paper_id": f"arxiv:{arxiv_id}" if arxiv_id else "",
        "arxiv_id": arxiv_id,
        "s2_id": None,
        "title": result.title or "",
        "authors": [a.name for a in (result.authors or [])],
        "abstract": (result.summary or "").strip(),
        "year": result.published.year if result.published else None,
        "venue": None,  # arxiv doesn't provide venue
        "url": result.entry_id or "",
        "pdf_url": result.pdf_url,
        "citation_count": None,  # arxiv doesn't provide this
        "categories": [c for c in (result.categories or [])],
        "source": "arxiv",
    }


def _normalize_s2_result(data: dict) -> dict:
    """Convert an S2 API paper JSON to PaperResult dict."""
    ext_ids = data.get("externalIds") or {}
    arxiv_id = ext_ids.get("ArXiv")
    s2_id = data.get("paperId", "")

    # Best URL: prefer arxiv abs page, fall back to S2 URL
    url = data.get("url", "")
    if arxiv_id:
        url = f"https://arxiv.org/abs/{arxiv_id}"

    # PDF URL from openAccessPdf
    pdf_url = None
    oap = data.get("openAccessPdf")
    if oap and isinstance(oap, dict):
        pdf_url = oap.get("url")
    elif arxiv_id:
        pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"

    return {
        "paper_id": f"arxiv:{arxiv_id}" if arxiv_id else f"s2:{s2_id}",
        "arxiv_id": arxiv_id,
        "s2_id": s2_id,
        "title": data.get("title", ""),
        "authors": [
            a.get("name", "") for a in (data.get("authors") or [])
        ],
        "abstract": (data.get("abstract") or "").strip(),
        "year": data.get("year"),
        "venue": data.get("venue") or None,
        "url": url,
        "pdf_url": pdf_url,
        "citation_count": data.get("citationCount"),
        "categories": data.get("fieldsOfStudy") or [],
        "source": "semantic_scholar",
    }


def _merge_paper_results(
    arxiv_papers: list[dict], s2_papers: list[dict]
) -> list[dict]:
    """Deduplicate and merge papers from both backends by arxiv_id.

    When the same paper appears in both results:
    - S2 provides: citation_count, venue, s2_id, fields_of_study
    - arxiv provides: categories, pdf_url (more reliable)
    - Merged result gets source="merged"
    """
    # Index S2 papers by arxiv_id for fast lookup
    s2_by_arxiv: dict[str, dict] = {}
    s2_unmatched: list[dict] = []
    for p in s2_papers:
        if p.get("arxiv_id"):
            s2_by_arxiv[p["arxiv_id"]] = p
        else:
            s2_unmatched.append(p)

    merged: list[dict] = []
    seen_arxiv_ids: set[str] = set()

    # Start with arxiv results, merge S2 data where available
    for p in arxiv_papers:
        aid = p.get("arxiv_id")
        if aid and aid in s2_by_arxiv:
            s2p = s2_by_arxiv[aid]
            p = {**p}  # copy before mutating
            p["s2_id"] = s2p.get("s2_id")
            p["citation_count"] = s2p.get("citation_count")
            p["venue"] = s2p.get("venue") or p.get("venue")
            # Prefer arxiv categories, but add S2 fields if arxiv has none
            if not p.get("categories") and s2p.get("categories"):
                p["categories"] = s2p["categories"]
            p["source"] = "merged"
            seen_arxiv_ids.add(aid)
        merged.append(p)

    # Add S2-only results (not matched to any arxiv result)
    for p in s2_papers:
        aid = p.get("arxiv_id")
        if aid and aid in seen_arxiv_ids:
            continue  # already merged
        if not aid:
            merged.append(p)
        elif aid not in seen_arxiv_ids:
            merged.append(p)
            seen_arxiv_ids.add(aid)

    return merged


def _parse_paper_id(paper_id: str) -> tuple[str, str]:
    """Parse a flexible paper ID into (type, canonical_id).

    Accepts:
        "2301.00001"           → ("arxiv", "2301.00001")
        "arxiv:2301.00001"     → ("arxiv", "2301.00001")
        "s2:abc123"            → ("s2", "abc123")
        "10.1234/foo"          → ("doi", "10.1234/foo")
        "https://arxiv.org/abs/2301.00001" → ("arxiv", "2301.00001")
        "https://arxiv.org/pdf/2301.00001.pdf" → ("arxiv", "2301.00001")

    Returns:
        (id_type, canonical_id) where id_type is "arxiv", "s2", or "doi".
    """
    paper_id = paper_id.strip()

    # Prefixed IDs
    if paper_id.startswith("arxiv:"):
        return ("arxiv", re.sub(r"v\d+$", "", paper_id[6:]))
    if paper_id.startswith("s2:"):
        return ("s2", paper_id[3:])

    # URLs
    arxiv_url_match = re.search(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})", paper_id)
    if arxiv_url_match:
        return ("arxiv", arxiv_url_match.group(1))

    # DOI pattern
    if paper_id.startswith("10."):
        return ("doi", paper_id)

    # Bare arxiv ID pattern (e.g., "2301.00001" or "2301.00001v2")
    if re.match(r"^\d{4}\.\d{4,5}(v\d+)?$", paper_id):
        return ("arxiv", re.sub(r"v\d+$", "", paper_id))

    # Assume S2 paper ID (40-char hex or numeric)
    return ("s2", paper_id)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def search_arxiv(
    query: str,
    max_results: int = 10,
    *,
    sort_by: str = "relevance",
    categories: list[str] | None = None,
) -> dict:
    """Search arxiv for papers.

    Free, no API key required. Auto-enforces 3-second rate limit per arxiv ToU.

    Args:
        query: Search query string (supports arxiv search syntax).
        max_results: Maximum papers to return.
        sort_by: Sort order — "relevance", "submitted", or "updated".
        categories: Filter by arxiv categories (e.g., ["cs.CV", "cs.RO"]).
            Appended to query as "cat:cs.CV OR cat:cs.RO".

    Returns:
        {"query": str, "papers": list[PaperResult],
         "backend": "arxiv", "error": str|None}
    """
    try:
        import arxiv
    except ImportError:
        return {
            "query": query, "papers": [], "backend": "arxiv",
            "error": "arxiv package not installed. pip install arxiv",
        }

    # Build query with category filters
    full_query = query
    if categories:
        cat_filter = " OR ".join(f"cat:{c}" for c in categories)
        full_query = f"({query}) AND ({cat_filter})"

    # Map sort_by to arxiv.SortCriterion
    sort_map = {
        "relevance": arxiv.SortCriterion.Relevance,
        "submitted": arxiv.SortCriterion.SubmittedDate,
        "updated": arxiv.SortCriterion.LastUpdatedDate,
    }
    sort_criterion = sort_map.get(sort_by, arxiv.SortCriterion.Relevance)

    _arxiv_rate_limit()

    try:
        client = arxiv.Client()
        search = arxiv.Search(
            query=full_query,
            max_results=max_results,
            sort_by=sort_criterion,
        )
        results = list(client.results(search))
        _arxiv_mark_done()  # record completion time for rate limiting
        papers = [_normalize_arxiv_result(r) for r in results]

        return {
            "query": full_query,
            "papers": papers,
            "backend": "arxiv",
            "error": None,
        }
    except Exception as e:
        _arxiv_mark_done()
        return {
            "query": full_query, "papers": [], "backend": "arxiv",
            "error": str(e),
        }


def search_semantic_scholar(
    query: str,
    max_results: int = 10,
    *,
    fields_of_study: list[str] | None = None,
    year: str | None = None,
    open_access_only: bool = False,
) -> dict:
    """Search Semantic Scholar for papers.

    Free tier — no key required. Set S2_API_KEY env var for higher rate limits.

    Args:
        query: Search query string.
        max_results: Maximum papers to return (S2 caps at 100).
        fields_of_study: Filter by S2 fields (e.g., ["Computer Science"]).
        year: Filter by year — "2024" or range "2023-2024".
        open_access_only: If True, only return papers with open access PDFs.

    Returns:
        {"query": str, "papers": list[PaperResult],
         "backend": "semantic_scholar", "error": str|None}
    """
    params: dict[str, Any] = {
        "query": query,
        "limit": min(max_results, 100),
        "fields": _S2_PAPER_FIELDS,
    }
    if fields_of_study:
        params["fieldsOfStudy"] = ",".join(fields_of_study)
    if year:
        params["year"] = year
    if open_access_only:
        params["openAccessPdf"] = ""

    data = _s2_get(f"{_S2_BASE}/paper/search", params=params)

    if "error" in data and isinstance(data["error"], str):
        return {
            "query": query, "papers": [], "backend": "semantic_scholar",
            "error": data["error"],
        }

    raw_papers = data.get("data", [])
    papers = [_normalize_s2_result(p) for p in raw_papers]

    return {
        "query": query,
        "papers": papers,
        "backend": "semantic_scholar",
        "error": None,
    }


def paper_search(
    query: str,
    max_results: int = 10,
    *,
    backend: str | None = None,
    categories: list[str] | None = None,
    year: str | None = None,
    sort_by: str = "relevance",
) -> dict:
    """Unified paper search across arxiv + Semantic Scholar.

    When backend=None (default), queries both and merges results:
    - Deduplicates by arxiv_id
    - Merges metadata (S2 citation counts + arxiv categories)
    - Ranks by citation count (if available), then by position

    Args:
        query: Search query.
        max_results: Max papers to return (each backend gets this limit).
        backend: Force a specific backend — "arxiv" or "s2". None = both.
        categories: arxiv category filter (e.g., ["cs.CV", "cs.RO"]).
        year: Year filter for S2 (e.g., "2024" or "2023-2024").
        sort_by: Sort for arxiv — "relevance", "submitted", "updated".

    Returns:
        {"query": str, "papers": list[PaperResult],
         "backends_used": list[str],
         "stats": {"arxiv_count": int, "s2_count": int, "merged_count": int,
                   "duplicates_removed": int},
         "error": str|None}
    """
    if backend == "arxiv":
        return search_arxiv(query, max_results, sort_by=sort_by, categories=categories)
    if backend == "s2":
        return search_semantic_scholar(
            query, max_results, year=year,
        )

    # Query both backends
    arxiv_result = search_arxiv(
        query, max_results, sort_by=sort_by, categories=categories,
    )
    s2_result = search_semantic_scholar(query, max_results, year=year)

    arxiv_papers = arxiv_result.get("papers", [])
    s2_papers = s2_result.get("papers", [])

    # Merge and deduplicate
    merged = _merge_paper_results(arxiv_papers, s2_papers)

    # Sort: papers with citation counts first (desc), then the rest
    merged.sort(
        key=lambda p: (p.get("citation_count") or -1),
        reverse=True,
    )

    # Collect errors (non-fatal — partial results are fine)
    errors = []
    backends_used = []
    if arxiv_result.get("error"):
        errors.append(f"arxiv: {arxiv_result['error']}")
    else:
        backends_used.append("arxiv")
    if s2_result.get("error"):
        errors.append(f"s2: {s2_result['error']}")
    else:
        backends_used.append("semantic_scholar")

    total_raw = len(arxiv_papers) + len(s2_papers)

    return {
        "query": query,
        "papers": merged[:max_results],
        "backends_used": backends_used,
        "stats": {
            "arxiv_count": len(arxiv_papers),
            "s2_count": len(s2_papers),
            "merged_count": len(merged),
            "duplicates_removed": total_raw - len(merged),
        },
        "error": "; ".join(errors) if errors else None,
    }


def get_paper(paper_id: str) -> dict:
    """Fetch full metadata for a single paper by ID.

    Accepts flexible identifiers:
        - arxiv ID: "2301.00001" or "arxiv:2301.00001"
        - S2 paper ID: "s2:abc123def456..."
        - DOI: "10.1234/foo.bar"
        - URL: "https://arxiv.org/abs/2301.00001"

    Tries Semantic Scholar first (richer metadata: citation counts, venue,
    related papers). Falls back to arxiv if S2 doesn't have the paper.

    Returns:
        {"paper": PaperResult | None, "error": str|None}
    """
    id_type, canonical = _parse_paper_id(paper_id)

    # Build S2 lookup ID
    if id_type == "arxiv":
        s2_lookup = f"ARXIV:{canonical}"
    elif id_type == "doi":
        s2_lookup = f"DOI:{canonical}"
    elif id_type == "s2":
        s2_lookup = canonical
    else:
        s2_lookup = canonical

    # Try S2 first
    data = _s2_get(
        f"{_S2_BASE}/paper/{s2_lookup}",
        params={"fields": _S2_PAPER_FIELDS},
    )

    if not data.get("error") and data.get("paperId"):
        return {"paper": _normalize_s2_result(data), "error": None}

    # S2 failed — try arxiv if we have an arxiv ID
    if id_type == "arxiv":
        try:
            import arxiv

            _arxiv_rate_limit()
            client = arxiv.Client()
            search = arxiv.Search(id_list=[canonical])
            results = list(client.results(search))
            _arxiv_mark_done()
            if results:
                return {
                    "paper": _normalize_arxiv_result(results[0]),
                    "error": None,
                }
        except Exception as e:
            return {"paper": None, "error": f"arxiv lookup failed: {e}"}

    # Nothing worked
    s2_err = data.get("error", "not found")
    return {
        "paper": None,
        "error": f"Paper not found. S2: {s2_err}. ID parsed as ({id_type}, {canonical}).",
    }

"""Web search routing — SearXNG (local) + Tavily (cloud) backends.

web_search() is the primary entry point. It auto-routes to whichever
backend is available: SearXNG (free, local) → Tavily (paid, cloud).

SearXNG setup:
    docker run -d -p 8888:8080 \
        -v ./searxng-settings.yml:/etc/searxng/settings.yml:ro \
        -e SEARXNG_BASE_URL=http://localhost:8888 \
        --name searxng searxng/searxng

    settings.yml must include:
        search:
          formats: [html, json]

Environment variables:
    SEARXNG_URL       — SearXNG instance URL. Auto-detected if not set:
                        tries host.docker.internal:8888 → 172.17.0.1:8888 → localhost:8888
    TAVILY_API_KEY    — Tavily API key (optional, for fallback)
"""

from __future__ import annotations

import logging
import os
from typing import Any

logger = logging.getLogger(__name__)

# Candidate URLs for reaching SearXNG from inside a Docker container.
# PTC containers use bridge networking — localhost doesn't reach the host.
# host.docker.internal works on Docker Desktop; 172.17.0.1 is the default
# bridge gateway on Linux; localhost works when running outside Docker.
# "searxng:8080" works on user-defined Docker networks (DNS resolution).
_SEARXNG_CANDIDATES = [
    "http://host.docker.internal:8888",
    "http://searxng:8080",
    "http://172.17.0.1:8888",
    "http://localhost:8888",
]

# ---------------------------------------------------------------------------
# Unified return schema (all backends return this)
# ---------------------------------------------------------------------------
# {
#     "query": str,
#     "results": [{"title": str, "url": str, "content": str, "score": float}],
#     "answer": str | None,
#     "backend": str,          # "searxng", "tavily", or "none"
#     "error": str | None,
# }


# ---------------------------------------------------------------------------
# web_search — the function agents call
# ---------------------------------------------------------------------------

def web_search(
    query: str,
    max_results: int = 10,
    *,
    engines: str | None = None,
    time_range: str | None = None,
    backend: str | None = None,
) -> dict:
    """Search the web from inside a PTC container.

    Auto-routes to the best available backend:
        1. SearXNG (free, local, unlimited) — if SEARXNG_URL is reachable
        2. Tavily (paid, cloud) — if TAVILY_API_KEY is set
        3. Returns error with setup guidance if neither is available

    Args:
        query: Search query string.
        max_results: Maximum results to return.
        engines: SearXNG-specific: comma-separated engine names
            (e.g., "google,bing,duckduckgo"). Ignored for Tavily.
        time_range: Filter by recency: "day", "week", "month", "year".
        backend: Force a specific backend ("searxng" or "tavily").
            If None, auto-routes.

    Returns:
        {"query": str, "results": [{"title", "url", "content", "score"}],
         "answer": str|None, "backend": str, "error": str|None}
    """
    if backend == "tavily":
        return search_tavily(query, max_results=max_results)

    if backend == "searxng":
        return search_searxng(
            query, max_results=max_results,
            engines=engines, time_range=time_range,
        )

    # Auto-route: try SearXNG first (free), fall back to Tavily
    # Resolve the SearXNG URL (handles container networking automatically)
    searxng_url = _resolve_searxng_url()

    if searxng_url:
        result = search_searxng(
            query, max_results=max_results,
            engines=engines, time_range=time_range,
            _override_url=searxng_url,
        )
        if not result.get("error"):
            return result
        logger.warning("SearXNG returned error, trying Tavily: %s", result["error"])

    # Fallback to Tavily
    if os.environ.get("TAVILY_API_KEY"):
        result = search_tavily(query, max_results=max_results)
        if not result.get("error"):
            return result

    return {
        "query": query,
        "results": [],
        "answer": None,
        "backend": "none",
        "error": (
            "No search backend available. Options:\n"
            "  1. Start SearXNG: docker run -d -p 8888:8080 searxng/searxng\n"
            "  2. Set TAVILY_API_KEY env var\n"
            "  3. Use WebSearch (Claude tool) outside PTC for discovery"
        ),
    }


# ---------------------------------------------------------------------------
# SearXNG backend
# ---------------------------------------------------------------------------

_searxng_resolved_url: str | None = None  # cached after first probe


def _resolve_searxng_url() -> str | None:
    """Find a reachable SearXNG instance. Caches the result.

    If SEARXNG_URL is set, uses that directly. Otherwise probes candidate
    URLs for container-to-host networking (Docker bridge, host.docker.internal,
    localhost).

    Returns the working URL, or None if SearXNG is unreachable.
    """
    global _searxng_resolved_url  # noqa: PLW0603
    if _searxng_resolved_url is not None:
        return _searxng_resolved_url

    explicit = os.environ.get("SEARXNG_URL")
    candidates = [explicit] if explicit else _SEARXNG_CANDIDATES

    try:
        import httpx
    except ImportError:
        return None

    for url in candidates:
        try:
            resp = httpx.get(f"{url.rstrip('/')}/", timeout=2)
            if resp.status_code == 200:
                _searxng_resolved_url = url
                logger.info("SearXNG found at %s", url)
                return url
        except Exception:
            continue

    # Last resort: try to discover SearXNG container IP dynamically.
    # On the default bridge network, Docker DNS doesn't resolve container
    # names — but we can inspect the container to get its IP.
    dynamic_url = _discover_searxng_container_ip()
    if dynamic_url:
        try:
            resp = httpx.get(f"{dynamic_url.rstrip('/')}/", timeout=2)
            if resp.status_code == 200:
                _searxng_resolved_url = dynamic_url
                logger.info("SearXNG found via container inspection at %s", dynamic_url)
                return dynamic_url
        except Exception:
            pass

    logger.info("SearXNG not reachable at any candidate URL")
    return None


def _discover_searxng_container_ip() -> str | None:
    """Try to find SearXNG container IP via /proc/net/fib_trie or env hints.

    Avoids shelling out to docker (may not be available inside container).
    Checks if the well-known SearXNG internal port (8080) is reachable on
    nearby IPs on the Docker bridge subnet.
    """
    try:
        import httpx
        import socket

        # Try resolving "searxng" via DNS (works on user-defined networks)
        try:
            ip = socket.gethostbyname("searxng")
            return f"http://{ip}:8080"
        except socket.gaierror:
            pass

        # Probe common container IPs on the bridge subnet (172.17.0.2-10)
        # SearXNG is typically the first or second container started.
        for last_octet in range(2, 11):
            ip = f"172.17.0.{last_octet}"
            try:
                resp = httpx.get(f"http://{ip}:8080/", timeout=1)
                if resp.status_code == 200:
                    return f"http://{ip}:8080"
            except Exception:
                continue

    except Exception:
        pass

    return None


def _searxng_available(url: str | None = None) -> bool:
    """Check if SearXNG is reachable. Uses cached probe result."""
    if url:
        # Explicit URL passed — check that specific one
        try:
            import httpx
            resp = httpx.get(f"{url.rstrip('/')}/", timeout=2)
            return resp.status_code == 200
        except Exception:
            return False
    return _resolve_searxng_url() is not None


def search_searxng(
    query: str,
    max_results: int = 10,
    *,
    engines: str | None = None,
    categories: str | None = None,
    language: str | None = None,
    time_range: str | None = None,
    safesearch: int = 0,
    _override_url: str | None = None,
) -> dict:
    """Search via a local SearXNG instance.

    SearXNG is a self-hosted metasearch engine that aggregates 242+
    search engines (Google, Bing, DDG, Brave, etc.). Free, unlimited,
    runs as a Docker container.

    The URL is resolved automatically for Docker container networking:
    SEARXNG_URL env var → host.docker.internal:8888 → 172.17.0.1:8888 → localhost:8888.

    Args:
        query: Search query string.
        max_results: Maximum results to return (SearXNG may return fewer).
        engines: Comma-separated engine names (e.g., "google,bing").
            If None, uses SearXNG's default engine set.
        categories: Comma-separated categories (e.g., "general,science").
        language: Language code (e.g., "en", "de").
        time_range: Filter by recency: "day", "week", "month", "year".
        safesearch: 0=off, 1=moderate, 2=strict.

    Returns:
        {"query": str, "results": [{"title", "url", "content", "score"}],
         "answer": None, "backend": "searxng", "error": str|None}
    """
    # Use override from web_search router, explicit env var, or auto-resolve
    base_url = (
        _override_url
        or os.environ.get("SEARXNG_URL")
        or _resolve_searxng_url()
        or "http://localhost:8888"  # last resort fallback
    )

    params: dict[str, Any] = {
        "q": query,
        "format": "json",
        "safesearch": safesearch,
    }
    if engines:
        params["engines"] = engines
    if categories:
        params["categories"] = categories
    if language:
        params["language"] = language
    if time_range:
        params["time_range"] = time_range

    try:
        import httpx
    except ImportError:
        return {
            "query": query, "results": [], "answer": None,
            "backend": "searxng", "error": "httpx not installed",
        }

    try:
        resp = httpx.get(
            f"{base_url.rstrip('/')}/search",
            params=params,
            timeout=15,
            headers={"Accept": "application/json"},
        )
        resp.raise_for_status()
        data = resp.json()
    except httpx.ConnectError:
        return {
            "query": query, "results": [], "answer": None,
            "backend": "searxng",
            "error": f"Cannot connect to SearXNG at {base_url}. "
                     f"Is it running? Start with: docker run -d -p 8888:8080 searxng/searxng",
        }
    except Exception as e:
        return {
            "query": query, "results": [], "answer": None,
            "backend": "searxng", "error": str(e),
        }

    # Normalize results to the unified schema
    raw_results = data.get("results", [])
    results = []
    for i, r in enumerate(raw_results[:max_results]):
        results.append({
            "title": r.get("title", ""),
            "url": r.get("url", ""),
            "content": r.get("content", r.get("snippet", "")),
            # SearXNG doesn't provide relevance scores — use position-based
            "score": round(1.0 - (i / max(max_results, 1)) * 0.5, 2),
        })

    return {
        "query": query,
        "results": results,
        "answer": None,
        "backend": "searxng",
        "error": None,
    }


# ---------------------------------------------------------------------------
# Tavily backend
# ---------------------------------------------------------------------------

def search_tavily(
    query: str,
    search_depth: str = "basic",
    include_answer: bool = False,
    include_domains: list[str] | None = None,
    max_results: int = 5,
) -> dict:
    """Search the web via Tavily's API.

    Returns structured, citation-ready results with relevance scores.
    Requires TAVILY_API_KEY environment variable.

    Args:
        query: Search query string.
        search_depth: "basic" (fast) or "advanced" (deeper, slower).
        include_answer: If True, includes LLM-synthesized answer alongside results.
        include_domains: Optional list of domains to restrict search to.
        max_results: Maximum results to return (default 5).

    Returns:
        {"query": str, "results": [{"title", "url", "content", "score"}],
         "answer": str|None, "backend": "tavily", "error": str|None}
    """
    api_key = os.environ.get("TAVILY_API_KEY", "")
    if not api_key:
        return {
            "query": query,
            "results": [],
            "answer": None,
            "backend": "tavily",
            "error": "TAVILY_API_KEY not set. Set it in the container environment "
                     "or use web_search() which auto-routes to SearXNG.",
        }

    try:
        from tavily import TavilyClient  # type: ignore[import-untyped]
    except ImportError:
        return {
            "query": query, "results": [], "answer": None,
            "backend": "tavily", "error": "tavily-python not installed",
        }

    try:
        client = TavilyClient(api_key=api_key)
        kwargs: dict[str, Any] = {
            "query": query,
            "search_depth": search_depth,
            "max_results": max_results,
        }
        if include_answer:
            kwargs["include_answer"] = True
        if include_domains:
            kwargs["include_domains"] = include_domains

        response = client.search(**kwargs)

        results = [
            {
                "title": r.get("title", ""),
                "url": r.get("url", ""),
                "content": r.get("content", ""),
                "score": r.get("score", 0.0),
            }
            for r in response.get("results", [])
        ]

        return {
            "query": query,
            "results": results,
            "answer": response.get("answer"),
            "backend": "tavily",
            "error": None,
        }

    except Exception as e:
        return {
            "query": query, "results": [], "answer": None,
            "backend": "tavily", "error": str(e),
        }

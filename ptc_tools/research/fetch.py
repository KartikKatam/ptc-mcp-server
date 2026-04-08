"""Fetch web content with automatic retry, rate limiting, and content extraction."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)
from trafilatura import extract as traf_extract

logger = logging.getLogger(__name__)

_DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; ResearchBot/1.0; +https://github.com)",
}

# ---------------------------------------------------------------------------
# Paywall detection — blocklist + HEAD probe
# ---------------------------------------------------------------------------

# Domains known to block bot fetches or require subscriptions.
# Checked before any HTTP request — zero network cost.
_PAYWALL_DOMAINS: set[str] = {
    # Medium network (returns login page or empty for bots)
    "medium.com",
    "towardsdatascience.com",
    "betterprogramming.pub",
    "levelup.gitconnected.com",
    "javascript.plainenglish.io",
    "python.plainenglish.io",
    "itnext.io",
    # News / business (hard paywalls)
    "wsj.com",
    "nytimes.com",
    "bloomberg.com",
    "ft.com",
    "economist.com",
    "theatlantic.com",
    "newyorker.com",
    "wired.com",
    # Tech news (soft paywalls / anti-bot)
    "venturebeat.com",
    "techcrunch.com",
    "thenewstack.io",
    "infoworld.com",
}

# URL path patterns that indicate a login/subscribe redirect
_PAYWALL_REDIRECT_PATTERNS = {
    "/login", "/signin", "/subscribe", "/register", "/paywall",
    "/membership", "/premium", "/gated",
}


def _extract_domain(url: str) -> str:
    """Extract domain from URL (e.g., 'https://foo.medium.com/bar' → 'medium.com')."""
    from urllib.parse import urlparse
    hostname = urlparse(url).hostname or ""
    parts = hostname.split(".")
    # Handle subdomains: foo.medium.com → medium.com
    if len(parts) >= 2:
        return ".".join(parts[-2:])
    return hostname


def is_paywalled(url: str) -> bool:
    """Check if a URL is from a known paywall domain. O(1) set lookup."""
    return _extract_domain(url) in _PAYWALL_DOMAINS


def head_probe(url: str, timeout: float = 3.0) -> dict:
    """Send a HEAD request to detect paywalls before full fetch.

    Checks for:
    - 402/403 status codes
    - Redirects to login/subscribe pages
    - Suspiciously small Content-Length (<2KB for what should be an article)

    Returns:
        {"url": str, "likely_paywalled": bool, "reason": str|None,
         "status": int, "error": str|None}
    """
    try:
        with httpx.Client(
            timeout=timeout, follow_redirects=True, headers=_DEFAULT_HEADERS,
        ) as client:
            resp = client.head(url)

            # Check status
            if resp.status_code in (402, 403):
                return {"url": url, "likely_paywalled": True,
                        "reason": f"HTTP {resp.status_code}", "status": resp.status_code, "error": None}

            # Check redirect destination
            final_url = str(resp.url).lower()
            for pattern in _PAYWALL_REDIRECT_PATTERNS:
                if pattern in final_url:
                    return {"url": url, "likely_paywalled": True,
                            "reason": f"Redirected to {pattern}", "status": resp.status_code, "error": None}

            # Check Content-Length (if present) — articles should be >2KB
            cl = resp.headers.get("content-length")
            if cl and int(cl) < 2000:
                return {"url": url, "likely_paywalled": True,
                        "reason": f"Content-Length {cl} (too small for article)", "status": resp.status_code, "error": None}

            return {"url": url, "likely_paywalled": False,
                    "reason": None, "status": resp.status_code, "error": None}

    except Exception as e:
        # Can't probe — don't block the fetch, let it try
        return {"url": url, "likely_paywalled": False,
                "reason": None, "status": 0, "error": str(e)}


def _fetch_raw(url: str, timeout: int = 15) -> httpx.Response:
    """Fetch URL with retry. Client is created once, retries reuse the connection.

    Raises on 4xx/5xx after retries exhausted.
    """
    with httpx.Client(
        timeout=timeout, follow_redirects=True, headers=_DEFAULT_HEADERS,
    ) as client:

        @retry(
            wait=wait_exponential(multiplier=1, min=2, max=60),
            stop=stop_after_attempt(4),
            retry=retry_if_exception_type(
                (httpx.HTTPStatusError, httpx.ConnectError, httpx.ReadTimeout),
            ),
        )
        def _do() -> httpx.Response:
            resp = client.get(url)
            resp.raise_for_status()
            return resp

        return _do()


def fetch_and_extract(url: str, output_format: str = "markdown") -> dict:
    """Fetch URL and extract clean content.

    Uses trafilatura as primary extractor. Falls back to inscriptis if
    trafilatura returns None or very little content.

    Returns: {"url": str, "content": str, "length": int, "status": int, "error": str|None}
    """
    try:
        resp = _fetch_raw(url)
        content = traf_extract(resp.text, url=str(resp.url), output_format=output_format)

        # Fallback: trafilatura returned nothing or too little
        if not content or len(content) < 50:
            try:
                from inscriptis import get_text
                content = get_text(resp.text)
            except ImportError:
                logger.warning("inscriptis not installed, using raw trafilatura result")

        return {
            "url": str(resp.url),
            "content": content or "",
            "length": len(content or ""),
            "status": resp.status_code,
            "error": None,
        }
    except Exception as e:
        return {"url": url, "content": "", "length": 0, "status": 0, "error": str(e)}


async def _afetch(client: httpx.AsyncClient, url: str) -> dict:
    """Async fetch single URL with manual retry logic."""
    for attempt in range(4):
        try:
            resp = await client.get(url)
            resp.raise_for_status()
            content = traf_extract(resp.text, url=str(resp.url), output_format="markdown")
            if not content or len(content) < 50:
                try:
                    from inscriptis import get_text
                    content = get_text(resp.text)
                except ImportError:
                    pass
            return {
                "url": str(resp.url),
                "content": content or "",
                "length": len(content or ""),
                "status": resp.status_code,
                "error": None,
            }
        except (httpx.HTTPStatusError, httpx.ConnectError, httpx.ReadTimeout) as e:
            if attempt == 3:
                return {"url": url, "content": "", "length": 0, "status": 0, "error": str(e)}
            await asyncio.sleep(2**attempt)

    return {"url": url, "content": "", "length": 0, "status": 0, "error": "max retries exceeded"}


def fetch_parallel(
    urls: list[str], max_concurrent: int = 5, timeout: int = 15,
) -> list[dict]:
    """Fetch multiple URLs in parallel with retry. Returns list of results in input order.

    Handles both sync and async calling contexts (safe inside PTC REPL).

    Args:
        urls: List of URLs to fetch.
        max_concurrent: Max simultaneous connections (default 5).
        timeout: Per-request timeout in seconds.
    """
    async def _run() -> list[dict]:
        sem = asyncio.Semaphore(max_concurrent)
        async with httpx.AsyncClient(
            timeout=timeout, follow_redirects=True, headers=_DEFAULT_HEADERS,
        ) as client:
            async def _limited(url: str) -> dict:
                async with sem:
                    return await _afetch(client, url)
            return list(await asyncio.gather(*[_limited(u) for u in urls]))

    # Handle nested event loop (PTC REPL may already have one running)
    try:
        asyncio.get_running_loop()
        # Already in async context — apply nest_asyncio to allow nested run
        import nest_asyncio  # type: ignore[import-untyped]
        nest_asyncio.apply()
    except RuntimeError:
        pass  # No running loop — asyncio.run() will work fine

    return asyncio.run(_run())


def fetch_structured(url: str) -> dict:
    """Fetch URL and try structured extraction first (JSON-LD/microdata), fall back to trafilatura.

    Returns: {"url": str, "structured": dict|None, "content": str,
              "source": "json-ld"|"microdata"|"trafilatura"|"error"}
    """
    try:
        resp = _fetch_raw(url)
    except Exception as e:
        return {"url": url, "structured": None, "content": "", "source": "error", "error": str(e)}

    try:
        import extruct
        data = extruct.extract(
            resp.text, base_url=str(resp.url),
            syntaxes=["json-ld", "microdata", "opengraph"],
        )
    except ImportError:
        data = {}

    if data.get("json-ld"):
        return {"url": str(resp.url), "structured": data["json-ld"], "content": "", "source": "json-ld"}
    if data.get("microdata"):
        return {"url": str(resp.url), "structured": data["microdata"], "content": "", "source": "microdata"}

    content = traf_extract(resp.text, url=str(resp.url), output_format="markdown") or ""
    return {
        "url": str(resp.url),
        "structured": data.get("opengraph"),
        "content": content,
        "source": "trafilatura",
    }

"""Content extraction pipeline — trafilatura → inscriptis → selectolax.

Each function handles a different extraction strategy. The agent picks
the right one based on what it needs from the page.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def extract_clean(html: str, url: str = "", output_format: str = "markdown") -> str:
    """Extract clean article text from HTML via trafilatura.

    Strips navigation, ads, sidebars, and boilerplate. Best for article-style
    pages where you want the main content.

    Args:
        html: Raw HTML string.
        url: Original URL (helps trafilatura with relative link resolution).
        output_format: "markdown", "text", or "xml".

    Returns:
        Clean extracted text, or empty string on failure.
    """
    try:
        from trafilatura import extract as traf_extract
        result = traf_extract(html, url=url, output_format=output_format)
        return result or ""
    except Exception as e:
        logger.warning("trafilatura extraction failed: %s", e)
        return ""


def extract_tables(html: str) -> str:
    """Extract text from HTML preserving tables and lists as aligned columns.

    Uses inscriptis for layout-preserving extraction. Best for pages with
    comparison tables, parameter tables, or structured lists that trafilatura
    would flatten.

    Returns:
        Plain text with whitespace-aligned columns. Not markdown tables,
        but visually structured enough for an LLM to parse rows and columns.
    """
    try:
        from inscriptis import get_text
        return get_text(html)
    except ImportError:
        logger.warning("inscriptis not installed, falling back to trafilatura")
        return extract_clean(html)


def extract_css(html: str, selector: str) -> list[str]:
    """Extract text from HTML elements matching a CSS selector.

    Uses selectolax for fast CSS selection. The surgical extraction tool —
    when the agent knows the page structure (e.g., "div.function dt.sig" for
    Sphinx API signatures), it extracts exactly what it needs.

    Args:
        html: Raw HTML string.
        selector: CSS selector (any valid selector works).

    Returns:
        List of text content from matching elements. Empty list if no matches.
    """
    try:
        from selectolax.parser import HTMLParser
        tree = HTMLParser(html)
        nodes = tree.css(selector)
        return [node.text(strip=True) for node in nodes if node.text(strip=True)]
    except ImportError:
        logger.warning("selectolax not installed, cannot use CSS selectors")
        return []
    except Exception as e:
        logger.warning("CSS extraction failed for %r: %s", selector, e)
        return []


def extract_metadata(html: str, url: str = "") -> dict:
    """Extract embedded structured data (JSON-LD, microdata, OpenGraph) from HTML.

    Uses extruct to parse schema.org data, OpenGraph tags, and microdata.
    Returns empty dicts per syntax if the page has no structured metadata.

    Args:
        html: Raw HTML string.
        url: Base URL for resolving relative links.

    Returns:
        {"json_ld": list, "microdata": list, "opengraph": list}
        Check `if result["json_ld"]:` before relying on structured data.
    """
    try:
        import extruct
        data = extruct.extract(
            html, base_url=url,
            syntaxes=["json-ld", "microdata", "opengraph"],
        )
        return {
            "json_ld": data.get("json-ld", []),
            "microdata": data.get("microdata", []),
            "opengraph": data.get("opengraph", []),
        }
    except ImportError:
        logger.warning("extruct not installed, cannot extract structured metadata")
        return {"json_ld": [], "microdata": [], "opengraph": []}
    except Exception as e:
        logger.warning("Metadata extraction failed: %s", e)
        return {"json_ld": [], "microdata": [], "opengraph": []}

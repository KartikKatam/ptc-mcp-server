"""Look up Python library APIs using griffe (static analysis of installed packages)."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def _find_site_packages() -> list[str]:
    """Find all site-packages directories."""
    return [p for p in sys.path if "site-packages" in p and Path(p).is_dir()]


def lookup_api(library: str, symbol: str = "") -> dict:
    """Extract API info for a Python symbol from an installed package.

    Uses griffe to statically analyze the installed package source. Handles
    common failure modes internally — if the package root fails to load, it
    tries submodules (core, api, models, etc.) until one resolves.

    Args:
        library: Package name (e.g., "pydantic", "requests").
        symbol: Optional dotted symbol path (e.g., "BaseModel.model_validate").
                If empty, returns module-level overview.

    Returns:
        {"library": str, "symbol": str, "found": bool,
         "signature": str|None, "parameters": list[dict]|None,
         "return_type": str|None, "docstring": str|None,
         "kind": str, "error": str|None}
    """
    try:
        from griffe import GriffeLoader
    except ImportError:
        return {"library": library, "symbol": symbol, "found": False,
                "error": "griffe not installed"}

    loader = GriffeLoader(search_paths=_find_site_packages())

    for attempt_target in _resolve_targets(library, symbol):
        try:
            obj = loader.load(attempt_target)
            if symbol and "." in symbol:
                for part in symbol.split("."):
                    obj = obj.members.get(part, obj)

            return _format_object(library, symbol, obj)
        except Exception:
            continue

    target = f"{library}.{symbol}" if symbol else library
    return {
        "library": library, "symbol": symbol, "found": False,
        "error": f"Could not resolve {target}. Try a submodule "
                 f"(e.g., '{library}.main' instead of '{library}').",
    }


def _resolve_targets(library: str, symbol: str) -> list[str]:
    """Generate fallback target paths for griffe loading."""
    targets: list[str] = []
    if symbol:
        targets.append(f"{library}.{symbol.split('.')[0]}")
    targets.append(library)
    for sub in ["main", "core", "api", "base", "models", "client"]:
        targets.append(f"{library}.{sub}")
    return targets


def _format_object(library: str, symbol: str, obj: Any) -> dict:
    """Format a griffe object into a clean result dict."""
    result: dict[str, Any] = {
        "library": library, "symbol": symbol, "found": True, "error": None,
        "kind": obj.kind.value if hasattr(obj.kind, "value") else str(obj.kind),
    }

    if hasattr(obj, "parameters"):
        result["signature"] = str(obj.signature) if hasattr(obj, "signature") else None
        result["parameters"] = [
            {
                "name": p.name,
                "type": str(p.annotation) if p.annotation else None,
                "default": str(p.default) if p.default else None,
            }
            for p in obj.parameters
        ]
        result["return_type"] = (
            str(obj.returns) if hasattr(obj, "returns") and obj.returns else None
        )

    if hasattr(obj, "docstring") and obj.docstring:
        result["docstring"] = obj.docstring.value[:500]  # Cap to prevent context bloat

    return result


def list_api(library: str, include_private: bool = False) -> dict:
    """List all public symbols in a library with their signatures.

    Returns: {"library": str, "symbols": [...], "error": str|None}
    """
    try:
        from griffe import GriffeLoader
        loader = GriffeLoader(search_paths=_find_site_packages())
    except ImportError:
        return {"library": library, "symbols": [], "error": "griffe not installed"}

    symbols: list[dict] = []
    for target in _resolve_targets(library, ""):
        try:
            mod = loader.load(target)
            for name, member in mod.members.items():
                if not include_private and name.startswith("_"):
                    continue
                entry: dict[str, Any] = {
                    "name": name,
                    "kind": member.kind.value if hasattr(member.kind, "value") else str(member.kind),
                }
                if hasattr(member, "signature"):
                    entry["signature"] = str(member.signature)
                symbols.append(entry)
            if symbols:
                break
        except Exception:
            continue

    return {
        "library": library,
        "symbols": symbols,
        "error": None if symbols else f"Could not load {library}",
    }


def lookup_devdocs(slug: str, query: str) -> dict:
    """Search devdocs.io for a library's documentation.

    Uses undocumented devdocs.io endpoints — handles 403s gracefully.

    Args:
        slug: devdocs slug (e.g., "python~3.12", "numpy~2.4", "requests").
        query: Search term within the library.

    Returns:
        {"slug": str, "query": str, "entries": [...],
         "content": str|None, "error": str|None}
    """
    import httpx

    try:
        resp = httpx.get(
            f"https://devdocs.io/docs/{slug}/index.json",
            timeout=10, follow_redirects=True,
        )
        resp.raise_for_status()
        index = resp.json()

        query_lower = query.lower()
        matches = [
            e for e in index.get("entries", [])
            if query_lower in e.get("name", "").lower()
        ][:10]

        content = None
        if matches:
            path = matches[0]["path"]
            content_resp = httpx.get(
                f"https://documents.devdocs.io/{slug}/{path}.html",
                timeout=10, follow_redirects=True,
            )
            if content_resp.status_code == 200:
                try:
                    from inscriptis import get_text
                    content = get_text(content_resp.text)[:2000]
                except ImportError:
                    content = content_resp.text[:2000]

        return {"slug": slug, "query": query, "entries": matches,
                "content": content, "error": None}

    except httpx.HTTPStatusError as e:
        error_msg = str(e)
        if e.response.status_code == 403:
            error_msg = "DevDocs rate-limited (403). Try griffe or fetch_and_extract on official docs URL."
        return {"slug": slug, "query": query, "entries": [], "content": None, "error": error_msg}

    except Exception as e:
        return {"slug": slug, "query": query, "entries": [], "content": None, "error": str(e)}

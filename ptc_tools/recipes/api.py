"""Two-pass API surface analysis — discover symbols, then extract details.

Pass 1: api_discover() — list all symbols in libraries with kind + signature.
Pass 2: api_extract() — detailed signatures + docstrings for selected symbols.

The agent provides judgment between passes (which symbols to examine).
The tool provides mechanics (griffe-based introspection, docstring extraction).

Usage:
    from ptc_tools.recipes.api import api_discover, api_extract
    import json

    # Pass 1: Discovery — agent gets symbol inventory
    disc = api_discover(["pydantic", "httpx"])
    print(json.dumps(disc, indent=2))
    # Agent reads symbol list, picks interesting ones

    # Pass 2: Extraction — agent picks symbols, gets full details
    deep = api_extract("pydantic", ["BaseModel", "Field", "model_validator"])
    print(json.dumps(deep, indent=2))
"""

from __future__ import annotations

import logging
import time

logger = logging.getLogger(__name__)


def api_discover(
    libraries: list[str],
    *,
    include_private: bool = False,
) -> dict:
    """Pass 1: Symbol inventory per library.

    Lists all public symbols (classes, functions, variables) for each
    library with their kind and signature. Uses griffe for introspection
    of installed packages — no network required.

    Args:
        libraries: List of library names to inventory (must be installed).
        include_private: Include _private symbols (default False).

    Returns:
        {
            "libraries": {
                lib: {
                    "symbols": [
                        {"name": str, "kind": str, "signature": str},
                        ...
                    ],
                    "symbol_count": int,
                    "error": str | None,
                },
                ...
            },
            "stats": {
                "libraries_queried": int,
                "total_symbols": int,
                "time_ms": float,
            },
        }
    """
    from ptc_tools.research.docs import list_api

    start = time.monotonic()
    result_libs: dict[str, dict] = {}
    total_symbols = 0

    for lib in libraries:
        try:
            api_result = list_api(lib, include_private=include_private)

            if api_result.get("error"):
                result_libs[lib] = {
                    "symbols": [],
                    "symbol_count": 0,
                    "error": api_result["error"],
                }
                continue

            # Normalize symbols to consistent format
            raw_symbols = api_result.get("symbols", api_result.get("members", []))
            symbols = []
            for sym in raw_symbols:
                if isinstance(sym, dict):
                    symbols.append({
                        "name": sym.get("name", ""),
                        "kind": sym.get("kind", sym.get("type", "unknown")),
                        "signature": sym.get("signature", ""),
                    })
                elif isinstance(sym, str):
                    symbols.append({"name": sym, "kind": "unknown", "signature": ""})

            total_symbols += len(symbols)
            result_libs[lib] = {
                "symbols": symbols,
                "symbol_count": len(symbols),
                "error": None,
            }
        except Exception as e:
            result_libs[lib] = {
                "symbols": [],
                "symbol_count": 0,
                "error": str(e),
            }

    elapsed = (time.monotonic() - start) * 1000

    return {
        "libraries": result_libs,
        "stats": {
            "libraries_queried": len(libraries),
            "total_symbols": total_symbols,
            "time_ms": round(elapsed, 1),
        },
    }


def api_extract(
    library: str,
    symbols: list[str],
) -> dict:
    """Pass 2: Detailed signatures + docstrings for selected symbols.

    For each symbol the agent chose from Pass 1 results, extracts the
    full signature, parameters, return type, and docstring.

    Args:
        library: Library name (e.g., "pydantic").
        symbols: List of symbol names to look up (e.g., ["BaseModel", "Field"]).

    Returns:
        {
            "library": str,
            "symbols": {
                name: {
                    "found": bool,
                    "kind": str,
                    "signature": str,
                    "parameters": list[dict] | None,
                    "return_type": str | None,
                    "docstring": str | None,
                    "error": str | None,
                },
                ...
            },
            "stats": {
                "requested": int,
                "found": int,
                "not_found": int,
                "time_ms": float,
            },
        }
    """
    from ptc_tools.research.docs import lookup_api

    start = time.monotonic()
    result_symbols: dict[str, dict] = {}
    found_count = 0

    for sym_name in symbols:
        try:
            # lookup_api takes library and optional symbol path
            result = lookup_api(library, sym_name)

            if result.get("error"):
                result_symbols[sym_name] = {
                    "found": False,
                    "kind": None,
                    "signature": None,
                    "parameters": None,
                    "return_type": None,
                    "docstring": None,
                    "error": result["error"],
                }
                continue

            found_count += 1
            result_symbols[sym_name] = {
                "found": True,
                "kind": result.get("kind", "unknown"),
                "signature": result.get("signature", ""),
                "parameters": result.get("parameters"),
                "return_type": result.get("return_type"),
                "docstring": result.get("docstring"),
                "error": None,
            }
        except Exception as e:
            result_symbols[sym_name] = {
                "found": False,
                "kind": None,
                "signature": None,
                "parameters": None,
                "return_type": None,
                "docstring": None,
                "error": str(e),
            }

    elapsed = (time.monotonic() - start) * 1000

    return {
        "library": library,
        "symbols": result_symbols,
        "stats": {
            "requested": len(symbols),
            "found": found_count,
            "not_found": len(symbols) - found_count,
            "time_ms": round(elapsed, 1),
        },
    }

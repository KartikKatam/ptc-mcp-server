"""ptc_tools.recipes — Two-pass recipe pairs across all analysis domains.

Each domain provides a discover/extract pair:
  - discover: Broad, cheap overview. Returns ranked items for agent judgment.
  - extract: Targeted, deep analysis of agent-selected items.

The agent provides judgment between passes. The tool provides mechanics.

Domains:
    codebase  — File ranking, clusters, symbol extraction
    paper     — Paper search, PDF extraction, citation graphs
    api       — Symbol inventory, signature/docstring lookup
    impact    — Blast radius, deep dependency analysis

Research recipes (research_discover/research_extract) remain in
ptc_tools.research.recipes — re-exported here for convenience.

Quick start:
    from ptc_tools.recipes import codebase_discover, codebase_extract
    from ptc_tools.recipes import paper_discover, paper_extract
    from ptc_tools.recipes import api_discover, api_extract
    from ptc_tools.recipes import impact_discover, impact_extract
    from ptc_tools.recipes import research_discover, research_extract
"""

from __future__ import annotations


def __getattr__(name: str):
    """Lazy imports — only load submodules when specific names are accessed."""
    _registry = {
        # codebase.py
        "codebase_discover": "ptc_tools.recipes.codebase",
        "codebase_extract": "ptc_tools.recipes.codebase",
        # paper.py
        "paper_discover": "ptc_tools.recipes.paper",
        "paper_extract": "ptc_tools.recipes.paper",
        # api.py
        "api_discover": "ptc_tools.recipes.api",
        "api_extract": "ptc_tools.recipes.api",
        # impact.py
        "impact_discover": "ptc_tools.recipes.impact",
        "impact_extract": "ptc_tools.recipes.impact",
        # re-export research recipes for convenience
        "research_discover": "ptc_tools.research.recipes",
        "research_extract": "ptc_tools.research.recipes",
    }

    if name in _registry:
        import importlib

        module = importlib.import_module(_registry[name])
        return getattr(module, name)

    raise AttributeError(f"module 'ptc_tools.recipes' has no attribute {name!r}")


__all__ = [
    "codebase_discover",
    "codebase_extract",
    "paper_discover",
    "paper_extract",
    "api_discover",
    "api_extract",
    "impact_discover",
    "impact_extract",
    "research_discover",
    "research_extract",
]

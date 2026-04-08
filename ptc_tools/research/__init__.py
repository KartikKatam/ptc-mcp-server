"""ptc_tools.research — Pre-built research functions for agents.

Import and call these in ptc_execute. They handle retries, error recovery,
and output formatting so you don't have to.

QUICKSTART:
    from ptc_tools.research import fetch_and_extract, lookup_api, search_tavily
    result = fetch_and_extract("https://docs.example.com/api")
    api = lookup_api("pydantic", "BaseModel.model_validate")
    hits = search_tavily("async ORM comparison Python 2026")

NOTE: Some functions require packages only available inside the PTC container
(httpx, tenacity, trafilatura, etc.). Import individual submodules if you
only need functions with no external deps:
    from ptc_tools.research.synthesis import score_confidence
    from ptc_tools.research.cache import cache_lookup
"""

from __future__ import annotations


def __getattr__(name: str):
    """Lazy imports — only load submodules when specific names are accessed."""
    _registry = {
        # fetch.py
        "fetch_and_extract": "ptc_tools.research.fetch",
        "fetch_parallel": "ptc_tools.research.fetch",
        "fetch_structured": "ptc_tools.research.fetch",
        # docs.py
        "lookup_api": "ptc_tools.research.docs",
        "lookup_devdocs": "ptc_tools.research.docs",
        "list_api": "ptc_tools.research.docs",
        # pdf.py
        "pdf_to_text": "ptc_tools.research.pdf",
        "pdf_to_markdown": "ptc_tools.research.pdf",
        "pdf_extract_tables": "ptc_tools.research.pdf",
        # search.py
        "web_search": "ptc_tools.research.search",
        "search_searxng": "ptc_tools.research.search",
        "search_tavily": "ptc_tools.research.search",
        # extract.py
        "extract_clean": "ptc_tools.research.extract",
        "extract_tables": "ptc_tools.research.extract",
        "extract_css": "ptc_tools.research.extract",
        "extract_metadata": "ptc_tools.research.extract",
        # synthesis.py
        "dedup_by_url": "ptc_tools.research.synthesis",
        "dedup_by_content": "ptc_tools.research.synthesis",
        "score_confidence": "ptc_tools.research.synthesis",
        "measure_tokens": "ptc_tools.research.synthesis",
        "build_comparison": "ptc_tools.research.synthesis",
        # cache.py
        "cache_lookup": "ptc_tools.research.cache",
        "cache_write": "ptc_tools.research.cache",
        # perspective.py
        "discover_perspectives": "ptc_tools.research.perspective",
        # pipelines.py
        "search_and_collect": "ptc_tools.research.pipelines",
        "fetch_and_map": "ptc_tools.research.pipelines",
        "extract_sentences": "ptc_tools.research.pipelines",
        "extract_paragraphs": "ptc_tools.research.pipelines",
        "known_entity_search": "ptc_tools.research.pipelines",
        "categorize": "ptc_tools.research.pipelines",
        "parse_releases": "ptc_tools.research.pipelines",
        "extract_sections": "ptc_tools.research.pipelines",
        # papers.py
        "search_arxiv": "ptc_tools.research.papers",
        "search_semantic_scholar": "ptc_tools.research.papers",
        "paper_search": "ptc_tools.research.papers",
        "get_paper": "ptc_tools.research.papers",
        # paper_pipelines.py
        "citation_graph": "ptc_tools.research.paper_pipelines",
        "related_papers": "ptc_tools.research.paper_pipelines",
        "paper_to_code": "ptc_tools.research.paper_pipelines",
        "paper_fetch_pdf": "ptc_tools.research.paper_pipelines",
        # recipes.py
        "research_discover": "ptc_tools.research.recipes",
        "research_extract": "ptc_tools.research.recipes",
        # confidence.py
        "score_claim": "ptc_tools.research.confidence",
        "cluster_sentences_to_claims": "ptc_tools.research.confidence",
    }

    if name in _registry:
        import importlib
        module = importlib.import_module(_registry[name])
        return getattr(module, name)

    raise AttributeError(f"module 'ptc_tools.research' has no attribute {name!r}")


__all__ = [
    "fetch_and_extract", "fetch_parallel", "fetch_structured",
    "lookup_api", "lookup_devdocs", "list_api",
    "pdf_to_markdown", "pdf_extract_tables",
    "web_search", "search_searxng", "search_tavily",
    "search_and_collect",
    "extract_clean", "extract_tables", "extract_css", "extract_metadata",
    "dedup_by_url", "dedup_by_content", "score_confidence", "measure_tokens", "build_comparison",
    "cache_lookup", "cache_write",
    "discover_perspectives",
    # pipelines
    "fetch_and_map", "extract_sentences", "extract_paragraphs",
    "known_entity_search", "categorize", "parse_releases", "extract_sections",
    # papers
    "search_arxiv", "search_semantic_scholar", "paper_search", "get_paper",
    # paper pipelines
    "citation_graph", "related_papers", "paper_to_code", "paper_fetch_pdf",
    # recipes
    "research_discover", "research_extract",
    # confidence
    "score_claim", "cluster_sentences_to_claims",
]

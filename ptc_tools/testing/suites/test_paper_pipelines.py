"""Tests for ptc_tools.research.paper_pipelines — citations, code, PDF."""

import shutil
from pathlib import Path

from ptc_tools.testing.runner import test

_PDF_DIR = Path("/tmp/ptc_papers")


def _clear_pdf_cache():
    if _PDF_DIR.exists():
        shutil.rmtree(_PDF_DIR)


# ---------------------------------------------------------------------------
# Network tests
# ---------------------------------------------------------------------------

@test(tags=["network"], timeout=30)
def test_citation_graph_depth1():
    from ptc_tools.research.paper_pipelines import citation_graph
    # ViT paper — well-cited, S2 should have it
    result = citation_graph("2010.11929", direction="citations",
                            depth=1, max_papers_per_level=5)
    assert result.get("error") is None, f"citation_graph error: {result['error']}"
    assert result["seed"] is not None, "Missing seed paper"
    assert isinstance(result["citations"], list)
    assert result["stats"]["api_calls"] >= 1


@test(tags=["network"], timeout=30)
def test_related_papers():
    from ptc_tools.research.paper_pipelines import related_papers
    result = related_papers("1706.03762", max_results=5)
    assert result.get("error") is None, f"related_papers error: {result['error']}"
    assert len(result.get("papers", [])) > 0, "No related papers found"


@test(tags=["network"], timeout=30)
def test_paper_to_code_known_paper():
    from ptc_tools.research.paper_pipelines import paper_to_code
    result = paper_to_code(arxiv_id="1706.03762")  # Attention Is All You Need
    repos = result.get("repositories", [])
    stats = result.get("stats", {})
    # Should find at least some repos (via GitHub search)
    assert stats.get("search_method") != "none", f"No search method tried: {stats}"
    # If repos found, verify enrichment schema
    if repos:
        repo = repos[0]
        assert "url" in repo, "Missing url"
        assert "owner" in repo, "Missing owner"


@test(tags=["network"], timeout=30)
def test_paper_to_code_relevance_filter():
    """Regression for NEW-2: should NOT return junk repos."""
    from ptc_tools.research.paper_pipelines import paper_to_code
    result = paper_to_code(arxiv_id="2010.11929")  # ViT
    repos = result.get("repositories", [])
    junk_names = {"chart.js", "powershell", "opencode", "awesome-list"}
    for repo in repos:
        name = repo.get("name", "").lower()
        assert name not in junk_names, f"Junk repo in results: {repo['name']}"


# ---------------------------------------------------------------------------
# Slow tests (PDF download + conversion)
# ---------------------------------------------------------------------------

@test(tags=["network"], timeout=30)
def test_paper_fetch_pdf_with_pages():
    """Fetch a paper PDF and extract specific pages."""
    _clear_pdf_cache()
    from ptc_tools.research.paper_pipelines import paper_fetch_pdf

    result = paper_fetch_pdf("1706.03762", pages=[0, 1, 2])
    assert result.get("error") is None, f"paper_fetch_pdf error: {result['error']}"
    assert result["pages_extracted"] > 0, "No pages extracted"
    assert len(result.get("content", "")) > 100, "Content too short"
    assert result.get("pdf_path"), "Missing pdf_path"


@test(tags=["network"], timeout=15)
def test_paper_fetch_pdf_all_pages_fast():
    """Without explicit pages, should extract ALL pages using fast plain text."""
    _clear_pdf_cache()
    import time
    from ptc_tools.research.paper_pipelines import paper_fetch_pdf

    t0 = time.monotonic()
    result = paper_fetch_pdf("2010.11929")  # ViT paper (~20 pages)
    elapsed = time.monotonic() - t0

    assert result.get("error") is None, f"paper_fetch_pdf error: {result['error']}"
    assert len(result.get("content", "")) > 500, "Content too short for full paper"
    # Fast text extraction: full paper should finish in <10s (download + extraction)
    assert elapsed < 10, f"Took {elapsed:.1f}s — should be <10s with plain text extraction"

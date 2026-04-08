"""Tests for ptc_tools.research.papers — arxiv, S2, unified search."""

from ptc_tools.testing.runner import test


# ---------------------------------------------------------------------------
# Fast tests (no network)
# ---------------------------------------------------------------------------

@test(tags=["fast"])
def test_parse_paper_id_formats():
    from ptc_tools.research.papers import _parse_paper_id

    # Bare arxiv ID
    kind, val = _parse_paper_id("2301.00774")
    assert kind == "arxiv", f"Expected arxiv, got {kind}"
    assert val == "2301.00774"

    # Prefixed arxiv
    kind, val = _parse_paper_id("arxiv:2301.00774v2")
    assert kind == "arxiv"
    assert val == "2301.00774", f"Should strip version: {val}"

    # URL
    kind, val = _parse_paper_id("https://arxiv.org/abs/1706.03762")
    assert kind == "arxiv"
    assert val == "1706.03762"

    # PDF URL
    kind, val = _parse_paper_id("https://arxiv.org/pdf/1706.03762v5")
    assert kind == "arxiv"

    # DOI
    kind, val = _parse_paper_id("10.1234/foo.bar")
    assert kind == "doi"

    # S2 prefix
    kind, val = _parse_paper_id("s2:abc123def456")
    assert kind == "s2"


@test(tags=["fast"])
def test_normalize_arxiv_result_schema():
    """Verify _normalize_arxiv_result produces all expected keys."""
    from unittest.mock import MagicMock
    from ptc_tools.research.papers import _normalize_arxiv_result

    mock = MagicMock()
    mock.entry_id = "http://arxiv.org/abs/2301.00001v1"
    mock.title = "Test Paper"
    mock.summary = "An abstract."
    mock.published.year = 2023
    mock.authors = [MagicMock(name="A. Author")]
    mock.pdf_url = "http://arxiv.org/pdf/2301.00001v1"
    mock.categories = ["cs.AI"]

    result = _normalize_arxiv_result(mock)
    required_keys = {
        "paper_id", "arxiv_id", "s2_id", "title", "authors",
        "abstract", "year", "venue", "url", "pdf_url",
        "citation_count", "categories", "source",
    }
    missing = required_keys - set(result.keys())
    assert not missing, f"Missing keys in PaperResult: {missing}"
    assert result["source"] == "arxiv"
    assert result["arxiv_id"] == "2301.00001"


@test(tags=["fast"])
def test_normalize_s2_result_schema():
    from ptc_tools.research.papers import _normalize_s2_result

    data = {
        "paperId": "abc123", "externalIds": {"ArXiv": "2301.00001"},
        "title": "Test Paper", "abstract": "An abstract.",
        "year": 2023, "venue": "NeurIPS", "citationCount": 100,
        "fieldsOfStudy": ["Computer Science"],
        "authors": [{"name": "A. Author"}],
        "openAccessPdf": {"url": "https://example.com/paper.pdf"},
        "url": "https://semanticscholar.org/paper/abc123",
    }
    result = _normalize_s2_result(data)
    assert result["source"] == "semantic_scholar"
    assert result["arxiv_id"] == "2301.00001"
    assert result["citation_count"] == 100
    assert result["s2_id"] == "abc123"


@test(tags=["fast"])
def test_merge_deduplicates_by_arxiv_id():
    from ptc_tools.research.papers import _merge_paper_results

    arxiv_papers = [
        {"arxiv_id": "2301.00001", "title": "Paper A", "source": "arxiv",
         "categories": ["cs.AI"], "citation_count": None, "venue": None, "s2_id": None},
    ]
    s2_papers = [
        {"arxiv_id": "2301.00001", "title": "Paper A", "source": "semantic_scholar",
         "categories": [], "citation_count": 50, "venue": "NeurIPS", "s2_id": "abc"},
        {"arxiv_id": None, "title": "Paper B", "source": "semantic_scholar",
         "categories": ["CS"], "citation_count": 10, "venue": None, "s2_id": "def"},
    ]
    merged = _merge_paper_results(arxiv_papers, s2_papers)
    assert len(merged) == 2, f"Expected 2 (1 merged + 1 S2-only), got {len(merged)}"

    # The merged paper should have S2's citation count
    paper_a = [p for p in merged if p.get("arxiv_id") == "2301.00001"][0]
    assert paper_a["citation_count"] == 50
    assert paper_a["source"] == "merged"


# ---------------------------------------------------------------------------
# Network tests (real API calls)
# ---------------------------------------------------------------------------

@test(tags=["network"], timeout=30, rate_limit_delay=3.0)
def test_search_arxiv_returns_results():
    from ptc_tools.research.papers import search_arxiv
    result = search_arxiv("transformer attention mechanism", max_results=3)
    assert result["error"] is None, f"search_arxiv error: {result['error']}"
    assert len(result["papers"]) > 0, "No papers returned"
    assert result["backend"] == "arxiv"

    paper = result["papers"][0]
    assert paper.get("title"), "Paper missing title"
    assert paper.get("arxiv_id"), "Paper missing arxiv_id"


@test(tags=["network"], timeout=30, rate_limit_delay=3.0)
def test_search_arxiv_category_filter():
    from ptc_tools.research.papers import search_arxiv
    result = search_arxiv("robot manipulation", max_results=3, categories=["cs.RO"])
    assert result["error"] is None
    assert len(result["papers"]) > 0
    # At least one paper should have cs.RO in categories
    has_ro = any("cs.RO" in p.get("categories", []) for p in result["papers"])
    assert has_ro, "No papers with cs.RO category"


@test(tags=["network"], timeout=15)
def test_search_semantic_scholar_returns_results():
    from ptc_tools.research.papers import search_semantic_scholar
    result = search_semantic_scholar("deep reinforcement learning", max_results=3)
    assert result["error"] is None, f"S2 error: {result['error']}"
    assert len(result["papers"]) > 0, "No S2 results"
    assert result["backend"] == "semantic_scholar"

    paper = result["papers"][0]
    assert paper.get("title"), "Paper missing title"
    assert paper.get("s2_id"), "Paper missing s2_id"


@test(tags=["network"], timeout=45, rate_limit_delay=3.0)
def test_paper_search_unified():
    from ptc_tools.research.papers import paper_search
    result = paper_search("visual SLAM odometry", max_results=5)
    assert result.get("papers"), f"No papers: {result.get('error')}"
    assert len(result.get("backends_used", [])) >= 1, "Should use at least one backend"
    assert "stats" in result


@test(tags=["network"], timeout=15)
def test_get_paper_by_arxiv_id():
    from ptc_tools.research.papers import get_paper
    result = get_paper("1706.03762")
    assert result.get("paper") is not None, f"get_paper failed: {result.get('error')}"
    paper = result["paper"]
    assert "attention" in paper["title"].lower(), f"Wrong paper: {paper['title']}"


@test(tags=["network"], timeout=30, rate_limit_delay=3.0)
def test_search_arxiv_rate_limit():
    """Verify rate limiter enforces >=3s between calls."""
    import time
    from ptc_tools.research.papers import search_arxiv

    times = []
    for _ in range(2):
        t0 = time.monotonic()
        search_arxiv("test", max_results=1)
        times.append(time.monotonic() - t0)

    # Second call should take >=3s (rate limited)
    assert times[1] >= 2.5, (
        f"Rate limiter not enforcing delay: call times = {times}"
    )

"""Tests for ptc_tools.recipes.paper — two-pass paper research."""

from ptc_tools.testing.runner import test


# ---------------------------------------------------------------------------
# Fast tests (mocked — validate structure, not network)
# ---------------------------------------------------------------------------


@test(tags=["fast"])
def test_discover_deduplicates_across_queries():
    """paper_discover() deduplicates papers found by multiple queries."""
    from unittest.mock import patch

    from ptc_tools.recipes.paper import paper_discover

    # Same paper returned by both queries (different metadata richness)
    call_count = [0]

    def mock_search(query, **kwargs):
        call_count[0] += 1
        if call_count[0] == 1:
            return {
                "papers": [
                    {
                        "arxiv_id": "2301.00001",
                        "title": "Attention Is All You Need v2",
                        "abstract": "Improved transformer architecture.",
                        "citationCount": 500,
                        "year": 2023,
                        "authors": [{"name": "A. Author"}],
                    },
                    {
                        "arxiv_id": "2302.00002",
                        "title": "BERT Revisited",
                        "abstract": "New BERT variant.",
                        "citationCount": 100,
                        "year": 2023,
                        "authors": [{"name": "B. Author"}],
                    },
                ],
            }
        else:
            return {
                "papers": [
                    {
                        "arxiv_id": "2301.00001",
                        "title": "Attention Is All You Need v2",
                        "abstract": "Improved transformer architecture.",
                        "citationCount": 500,
                        "year": 2023,
                        "authors": [{"name": "A. Author"}],
                    },
                ],
            }

    with patch("ptc_tools.research.papers.paper_search", side_effect=mock_search):
        result = paper_discover(
            queries=["transformer architecture", "attention mechanism"],
        )

    assert len(result["papers"]) == 2, "Should dedup to 2 unique papers"
    # The paper found by both queries should have query_count=2
    attn_paper = next(p for p in result["papers"] if p["arxiv_id"] == "2301.00001")
    assert attn_paper["query_count"] == 2
    assert result["stats"]["queries_run"] == 2


@test(tags=["fast"])
def test_discover_sorts_by_citations():
    """Papers sorted by citation count descending."""
    from unittest.mock import patch

    from ptc_tools.recipes.paper import paper_discover

    def mock_search(query, **kwargs):
        return {
            "papers": [
                {"arxiv_id": "low", "title": "Low Cite", "citationCount": 10, "authors": []},
                {"arxiv_id": "high", "title": "High Cite", "citationCount": 1000, "authors": []},
                {"arxiv_id": "mid", "title": "Mid Cite", "citationCount": 100, "authors": []},
            ],
        }

    with patch("ptc_tools.research.papers.paper_search", side_effect=mock_search):
        result = paper_discover(queries=["test query"])

    cites = [p["citation_count"] for p in result["papers"]]
    assert cites == sorted(cites, reverse=True), "Papers should be sorted by citation count desc"


@test(tags=["fast"])
def test_extract_fetches_selected():
    """paper_extract() fetches PDF for each selected paper."""
    from unittest.mock import patch

    from ptc_tools.recipes.paper import paper_extract

    def mock_fetch(paper_id, **kwargs):
        return {"markdown": f"# Paper {paper_id}\nContent here.", "error": None}

    with (
        patch("ptc_tools.research.paper_pipelines.paper_fetch_pdf", side_effect=mock_fetch),
    ):
        result = paper_extract(["2301.00001", "2302.00002"])

    assert "2301.00001" in result["papers"]
    assert "2302.00002" in result["papers"]
    assert result["papers"]["2301.00001"]["full_text"] is not None
    assert result["stats"]["papers_fetched"] == 2
    assert result["stats"]["papers_failed"] == 0


@test(tags=["fast"])
def test_extract_optional_citations_code():
    """Citations and code search flags are respected."""
    from unittest.mock import patch

    from ptc_tools.recipes.paper import paper_extract

    cite_called = []
    code_called = []

    def mock_fetch(paper_id, **kwargs):
        return {"markdown": "content", "error": None}

    def mock_citation(*a, **kw):
        cite_called.append(True)
        return {"seed": "x", "citations": [], "references": []}

    def mock_code(*a, **kw):
        code_called.append(True)
        return {"repos": []}

    with (
        patch("ptc_tools.research.paper_pipelines.paper_fetch_pdf", side_effect=mock_fetch),
        patch("ptc_tools.research.paper_pipelines.citation_graph", side_effect=mock_citation),
        patch("ptc_tools.research.paper_pipelines.paper_to_code", side_effect=mock_code),
    ):
        # Without flags — should not call citation_graph or paper_to_code
        paper_extract(["2301.00001"], citations=False, code=False)
        assert len(cite_called) == 0
        assert len(code_called) == 0

        # With flags
        paper_extract(["2301.00001"], citations=True, code=True)
        assert len(cite_called) == 1
        assert len(code_called) == 1


# ---------------------------------------------------------------------------
# Network tests (real API calls — requires network access)
# ---------------------------------------------------------------------------


@test(tags=["network"], timeout=30.0, rate_limit_delay=3.0)
def test_discover_real_transformers():
    """Real discovery: transformer architecture papers."""
    from ptc_tools.recipes.paper import paper_discover

    result = paper_discover(
        queries=["attention mechanism transformer architecture"],
        max_results=5,
    )

    assert len(result["papers"]) >= 1, "Should find at least 1 paper"
    assert result["stats"]["queries_run"] == 1
    # Top paper should have significant citations
    assert result["papers"][0]["citation_count"] >= 1


@test(tags=["network"], timeout=30.0, rate_limit_delay=3.0)
def test_discover_real_robotics():
    """Real discovery: sim-to-real robotics papers."""
    from ptc_tools.recipes.paper import paper_discover

    result = paper_discover(
        queries=["sim-to-real transfer dexterous manipulation"],
        categories=["cs.RO"],
        max_results=5,
    )

    assert len(result["papers"]) >= 1, "Should find at least 1 robotics paper"


@test(tags=["network", "slow"], timeout=120.0, rate_limit_delay=3.0)
def test_two_pass_integration():
    """Full two-pass flow: discover → pick top paper → extract."""
    from ptc_tools.recipes.paper import paper_discover, paper_extract

    # Pass 1
    disc = paper_discover(
        queries=["RLHF reinforcement learning human feedback"],
        max_results=5,
    )
    assert len(disc["papers"]) >= 1

    # Pick top paper with an arxiv_id
    top_paper = None
    for p in disc["papers"]:
        if p.get("arxiv_id"):
            top_paper = p
            break
    assert top_paper is not None, "Should find at least 1 paper with arxiv_id"

    # Pass 2
    deep = paper_extract([top_paper["arxiv_id"]], max_pages=5)
    assert top_paper["arxiv_id"] in deep["papers"]
    # Either got text or a clear error
    entry = deep["papers"][top_paper["arxiv_id"]]
    assert entry["full_text"] is not None or entry["error"] is not None

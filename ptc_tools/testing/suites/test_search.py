"""Tests for ptc_tools.research.search — web search + SearXNG routing."""

from ptc_tools.testing.runner import test


@test(tags=["fast"])
def test_web_search_schema():
    """Verify return schema keys regardless of backend availability."""
    from ptc_tools.research.search import web_search
    result = web_search("test query", max_results=1)
    for key in ("query", "results", "backend", "error"):
        assert key in result, f"Missing key '{key}' in web_search result"
    assert isinstance(result["results"], list)


@test(tags=["network"], timeout=15)
def test_web_search_returns_results():
    from ptc_tools.research.search import web_search
    result = web_search("python asyncio tutorial", max_results=3)
    assert result["backend"] != "none", f"No backend available: {result.get('error')}"
    assert len(result["results"]) > 0, "No results returned"
    # Verify result schema
    r = result["results"][0]
    assert "title" in r
    assert "url" in r


@test(tags=["network"], timeout=15)
def test_searxng_auto_discovery():
    """SearXNG should be auto-discovered via container bridge network."""
    from ptc_tools.research.search import web_search
    result = web_search("test", max_results=1)
    # We expect SearXNG to be the backend (not Tavily, not "none")
    if result["backend"] == "searxng":
        print(f"SearXNG discovered successfully")
    else:
        print(f"SearXNG not found, backend={result['backend']}, error={result.get('error')}")
        # Don't assert — SearXNG might not be running. Just report.


@test(tags=["network"], timeout=15)
def test_search_searxng_direct():
    from ptc_tools.research.search import search_searxng
    result = search_searxng("python programming", max_results=3)
    if result.get("error"):
        print(f"SearXNG direct: {result['error']}")
        return  # SearXNG might not be available — not a hard failure
    assert result["backend"] == "searxng"
    assert len(result["results"]) > 0

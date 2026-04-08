"""Tests for ptc_tools.research.recipes — two-pass research pipeline."""

from ptc_tools.testing.runner import test


# ---------------------------------------------------------------------------
# Fast tests (mocked — validate structure, not network)
# ---------------------------------------------------------------------------


@test(tags=["fast"])
def test_discover_returns_ranked_snippets():
    """research_discover() returns deduplicated, ranked search results with snippets."""
    from unittest.mock import patch

    from ptc_tools.research.recipes import research_discover

    mock_search = {
        "ranked": [
            {"url": "https://example.com/a", "title": "Source A",
             "snippet": "Pydantic V2 is 5-50x faster than V1 due to Rust core.",
             "query_count": 2, "best_score": 0.95, "queries": ["q1", "q2"]},
            {"url": "https://example.com/b", "title": "Source B",
             "snippet": "msgspec outperforms Pydantic in serialization benchmarks.",
             "query_count": 1, "best_score": 0.8, "queries": ["q1"]},
        ],
        "stats": {"queries_run": 2, "total_hits": 3, "unique_urls": 2, "backend": "mock"},
        "errors": [],
    }

    with patch("ptc_tools.research.pipelines.search_and_collect", return_value=mock_search):
        result = research_discover(
            queries=["Pydantic V2 benchmarks", "msgspec vs Pydantic speed"],
        )

    assert "results" in result
    assert "stats" in result
    assert "queries" in result
    assert len(result["results"]) == 2
    # Ranked by query_count desc
    assert result["results"][0]["query_count"] >= result["results"][1]["query_count"]
    # Snippets present
    assert "snippet" in result["results"][0]
    assert "Pydantic" in result["results"][0]["snippet"]


@test(tags=["fast"])
def test_extract_sections_and_entities():
    """research_extract() fetches sources and extracts sections + entities."""
    from unittest.mock import patch

    from ptc_tools.research.recipes import research_extract

    mock_fetch = {
        "content": {
            "pydantic_docs": (
                "## Performance\n"
                "Pydantic V2 is 5-50x faster than V1. The core validation logic "
                "is written in Rust using pydantic-core.\n\n"
                "## Migration\n"
                "To migrate from V1 to V2, update your model_validator decorators. "
                "msgspec is an alternative for pure serialization.\n\n"
                "## Other\n"
                "Some unrelated content here."
            ),
        },
        "stats": {"fetched": 1, "failed": [], "skipped_paywall": [], "total_chars": 300},
        "warnings": [],
    }

    with patch("ptc_tools.research.pipelines.fetch_and_map", return_value=mock_fetch):
        result = research_extract(
            sources={"pydantic_docs": "https://docs.pydantic.dev/perf"},
            sections=["Performance", "Migration"],
            entities=["Pydantic V2", "msgspec", "cattrs"],
        )

    # Content returned
    assert "pydantic_docs" in result["content"]

    # Sections extracted
    assert "pydantic_docs" in result["sections"]
    secs = result["sections"]["pydantic_docs"]
    assert "Performance" in secs
    assert "Rust" in secs["Performance"] or "faster" in secs["Performance"]

    # Entities found
    assert "Pydantic V2" in result["entities"]
    assert result["entities"]["Pydantic V2"]["source_count"] >= 1
    assert "msgspec" in result["entities"]
    # cattrs not mentioned in content
    assert result["entities"]["cattrs"]["source_count"] == 0

    # Consensus ranking
    assert len(result["entity_consensus"]) >= 1


@test(tags=["fast"])
def test_extract_without_optional_params():
    """research_extract() works with just sources, no sections or entities."""
    from unittest.mock import patch

    from ptc_tools.research.recipes import research_extract

    mock_fetch = {
        "content": {"src": "Some content about Python frameworks."},
        "stats": {"fetched": 1, "failed": [], "skipped_paywall": [], "total_chars": 40},
        "warnings": [],
    }

    with patch("ptc_tools.research.pipelines.fetch_and_map", return_value=mock_fetch):
        result = research_extract(sources={"src": "https://example.com"})

    assert "src" in result["content"]
    assert result["sections"] == {}
    assert result["entities"] == {}


# ---------------------------------------------------------------------------
# Network tests (real SearXNG + fetch)
# ---------------------------------------------------------------------------


@test(tags=["network"])
def test_discover_real():
    """Real discovery with SearXNG — returns ranked snippets."""
    from ptc_tools.research.recipes import research_discover

    result = research_discover(
        queries=[
            "Pydantic V2 performance benchmarks Rust core",
            "msgspec vs Pydantic serialization speed",
        ],
    )

    assert len(result["results"]) >= 1, "Should find at least 1 result"
    assert result["stats"]["queries_run"] == 2
    # Check snippets are present
    for r in result["results"][:3]:
        assert "snippet" in r
        assert "url" in r


@test(tags=["network"])
def test_extract_real():
    """Real fetch + extraction from a known URL."""
    from ptc_tools.research.recipes import research_extract

    result = research_extract(
        sources={"pydantic": "https://docs.pydantic.dev/latest/"},
        sections=["Performance"],
        entities=["Pydantic", "Rust"],
    )

    assert result["stats"]["fetched"] >= 1
    assert "pydantic" in result["content"]
    # Entity search should find "Pydantic" on its own docs page
    assert result["entities"]["Pydantic"]["source_count"] >= 1


@test(tags=["network"])
def test_two_pass_integration():
    """Full two-pass flow: discover → pick sources → extract."""
    from ptc_tools.research.recipes import research_discover, research_extract

    # Pass 1
    disc = research_discover(queries=["Python type checker mypy pyright comparison"])

    assert len(disc["results"]) >= 1
    # Pick top 2 sources
    top_sources = {}
    for r in disc["results"][:2]:
        name = r["title"][:40] or r["url"][:40]
        top_sources[name] = r["url"]

    # Pass 2
    deep = research_extract(
        sources=top_sources,
        entities=["mypy", "pyright"],
    )

    assert deep["stats"]["fetched"] >= 1
    # At least one entity should be found
    total_mentions = sum(
        e.get("source_count", 0) for e in deep["entities"].values()
    )
    assert total_mentions >= 1, "Should find at least one entity mention"

"""Tests for ptc_tools.research.pipelines — extraction and composition."""

from ptc_tools.testing.runner import test


@test(tags=["fast"])
def test_extract_sentences_keywords():
    from ptc_tools.research.pipelines import extract_sentences
    text = (
        "Claude Code supports hooks for automation and workflow control. "
        "The MCP protocol connects external tools and services to agents reliably. "
        "This sentence has no relevant keywords at all. "
        "Hooks run scripts at specific lifecycle points in the workflow."
    )
    results = extract_sentences(text, ["hooks", "MCP"], dedup_threshold=95)
    texts = [r["text"] for r in results]
    assert any("hooks" in t.lower() for t in texts), "Should find 'hooks' sentences"
    assert any("MCP" in t for t in texts), "Should find 'MCP' sentences"
    assert all("no relevant keywords" not in t for t in texts), "Should exclude irrelevant"


@test(tags=["fast"])
def test_known_entity_search_case_insensitive():
    """Regression for NEW-4: hyphen/case flexibility."""
    from ptc_tools.research.pipelines import known_entity_search
    content = {
        "source1": "We use domain-randomization for sim-to-real transfer.",
        "source2": "Domain Randomization is key to robust policies.",
        "source3": "No mention of the technique here.",
    }
    result = known_entity_search(content, ["domain randomization", "sim-to-real"])
    dr = result["entities"]["domain randomization"]
    assert dr["source_count"] >= 2, (
        f"'domain randomization' should match source1 (hyphenated) and source2 "
        f"(capitalized), got {dr['source_count']} sources: {dr['sources']}"
    )
    sr = result["entities"]["sim-to-real"]
    assert sr["source_count"] >= 1, f"'sim-to-real' should match source1"


@test(tags=["fast"])
def test_categorize_keyword_buckets():
    from ptc_tools.research.pipelines import categorize
    items = [
        {"text": "Python is great for machine learning"},
        {"text": "Rust offers memory safety without garbage collection"},
        {"text": "JavaScript runs in the browser"},
        {"text": "This has no matching keywords"},
    ]
    keyword_dict = {
        "ml": ["machine learning", "neural"],
        "systems": ["rust", "memory", "garbage"],
        "web": ["javascript", "browser"],
    }
    result = categorize(items, keyword_dict)
    assert len(result["categorized"]["ml"]) >= 1
    assert len(result["categorized"]["systems"]) >= 1
    stats = result["stats"]
    assert stats["total"] == 4


@test(tags=["fast"])
def test_extract_sections_dict_patterns():
    from ptc_tools.research.pipelines import extract_sections
    text = """# Introduction
This is the introduction section with some content.

# Methods
We used the following methods for our research.

# Results
The results show improvement.
"""
    result = extract_sections(
        text,
        patterns={"intro": "Introduction", "methods": "Methods"},
        max_chars=200,
    )
    sections = result.get("sections", {})
    assert "intro" in sections, f"Missing 'intro' section: {list(sections.keys())}"
    assert "introduction" in sections["intro"].lower()


@test(tags=["network"], timeout=30)
def test_fetch_and_map_real():
    from ptc_tools.research.pipelines import fetch_and_map
    sources = {
        "python-org": "https://www.python.org/",
        "httpbin": "https://httpbin.org/html",
    }
    result = fetch_and_map(sources, timeout=15)
    content = result.get("content", {})
    stats = result.get("stats", {})
    # stats key is "fetched", not "success"
    fetched = stats.get("fetched", stats.get("success", 0))
    assert fetched >= 1, f"At least one source should succeed: {stats}"
    assert any(len(v) > 0 for v in content.values()), "Should have non-empty content"

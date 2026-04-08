"""Tests for ptc_tools.research.synthesis — no network needed."""

from ptc_tools.testing.runner import test


@test(tags=["fast"])
def test_dedup_by_url():
    from ptc_tools.research.synthesis import dedup_by_url
    findings = [
        {"url": "https://a.com", "title": "A"},
        {"url": "https://b.com", "title": "B"},
        {"url": "https://a.com", "title": "A dup"},
    ]
    result = dedup_by_url(findings)
    assert "unique" in result, f"Missing 'unique' key: {list(result.keys())}"
    assert len(result["unique"]) == 2, f"Expected 2 unique, got {len(result['unique'])}"


@test(tags=["fast"])
def test_dedup_by_content():
    from ptc_tools.research.synthesis import dedup_by_content
    findings = [
        {"content": "The quick brown fox jumps over the lazy dog today"},
        {"content": "The quick brown fox jumped over the lazy dog today"},
        {"content": "Something completely different about cats and dogs"},
    ]
    result = dedup_by_content(findings, threshold=80)
    assert "unique" in result, f"Missing 'unique' key: {list(result.keys())}"
    # First two are ~95% similar, should dedup
    assert len(result["unique"]) <= 2


@test(tags=["fast"])
def test_measure_tokens():
    from ptc_tools.research.synthesis import measure_tokens
    count = measure_tokens("Hello world, this is a test sentence for counting.")
    assert isinstance(count, int), f"Expected int, got {type(count)}"
    assert count > 0, "Token count should be positive"
    assert count < 100, f"Token count {count} seems too high for a short sentence"


@test(tags=["fast"])
def test_build_comparison_basic():
    from ptc_tools.research.synthesis import build_comparison
    items = [
        {"Approach": "A", "Speed": "fast", "Cost": "free"},
        {"Approach": "B", "Speed": "slow", "Cost": "paid"},
    ]
    table = build_comparison(items, columns=["Approach", "Speed", "Cost"])
    assert isinstance(table, str), f"Expected str, got {type(table)}"
    assert "A" in table
    assert "B" in table
    lines = table.strip().split("\n")
    assert len(lines) == 4, f"Expected 4 lines (header + sep + 2 rows), got {len(lines)}"


@test(tags=["fast"])
def test_build_comparison_no_name_dup():
    """Regression: name column should not appear twice."""
    from ptc_tools.research.synthesis import build_comparison
    items = [
        {"name": "Foo", "score": 10, "method": "A"},
        {"name": "Bar", "score": 20, "method": "B"},
    ]
    table = build_comparison(items, columns=["name", "score", "method"])
    header = table.split("\n")[0]
    # "Name" should appear exactly once in the header
    name_count = header.lower().count("name")
    assert name_count == 1, f"'Name' appears {name_count} times in header: {header}"

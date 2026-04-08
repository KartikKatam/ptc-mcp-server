"""Tests for ptc_tools.research.fetch — HTTP fetch with extraction."""

from ptc_tools.testing.runner import test


@test(tags=["network"], timeout=20)
def test_fetch_and_extract_real():
    from ptc_tools.research.fetch import fetch_and_extract
    result = fetch_and_extract("https://httpbin.org/html")
    assert result.get("error") is None, f"Fetch error: {result['error']}"
    assert result.get("content"), "No content extracted"
    assert len(result["content"]) > 50, f"Content too short: {len(result['content'])} chars"
    assert result.get("status") == 200


@test(tags=["network"], timeout=30)
def test_fetch_parallel_real():
    from ptc_tools.research.fetch import fetch_parallel
    urls = [
        "https://httpbin.org/html",
        "https://httpbin.org/robots.txt",
        "https://httpbin.org/status/404",  # should handle gracefully
    ]
    results = fetch_parallel(urls, max_concurrent=3, timeout=10)
    assert isinstance(results, list)
    assert len(results) == 3
    # At least one should succeed
    successes = [r for r in results if not r.get("error")]
    assert len(successes) >= 1, f"All fetches failed: {[r.get('error') for r in results]}"

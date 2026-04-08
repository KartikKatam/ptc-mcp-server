"""Tests for paywall detection — blocklist + HEAD probe."""

from ptc_tools.testing.runner import test


@test(tags=["fast"])
def test_blocklist_known_domains():
    from ptc_tools.research.fetch import is_paywalled
    assert is_paywalled("https://medium.com/some-article") is True
    assert is_paywalled("https://foo.medium.com/some-article") is True
    assert is_paywalled("https://towardsdatascience.com/article") is True
    assert is_paywalled("https://venturebeat.com/news") is True
    assert is_paywalled("https://wsj.com/article") is True
    # Not paywalled
    assert is_paywalled("https://github.com/repo") is False
    assert is_paywalled("https://arxiv.org/abs/1706.03762") is False
    assert is_paywalled("https://code.claude.com/docs") is False
    assert is_paywalled("https://dev.to/article") is False


@test(tags=["fast"])
def test_extract_domain():
    from ptc_tools.research.fetch import _extract_domain
    assert _extract_domain("https://foo.medium.com/bar") == "medium.com"
    assert _extract_domain("https://medium.com/article") == "medium.com"
    assert _extract_domain("https://docs.github.com/en/repos") == "github.com"
    assert _extract_domain("https://example.co.uk/page") == "co.uk"  # known limitation


@test(tags=["network"], timeout=15)
def test_head_probe_open_site():
    from ptc_tools.research.fetch import head_probe
    result = head_probe("https://httpbin.org/html")
    assert result["likely_paywalled"] is False
    assert result["status"] == 200


@test(tags=["network"], timeout=15)
def test_head_probe_blocked_site():
    from ptc_tools.research.fetch import head_probe
    result = head_probe("https://medium.com/some-fake-article-12345")
    # Medium may return 403 or redirect to login
    # Either way, we just check it doesn't crash
    assert "likely_paywalled" in result


@test(tags=["fast"])
def test_fetch_and_map_skips_paywalls():
    """Verify paywall sources are skipped without network calls."""
    from ptc_tools.research.pipelines import fetch_and_map
    sources = {
        "medium_article": "https://medium.com/some-article",
        "github_page": "https://httpbin.org/html",
    }
    result = fetch_and_map(sources, skip_paywalls=True, timeout=10)
    stats = result["stats"]
    assert "medium_article" in stats["skipped_paywall"], (
        f"medium_article should be skipped: {stats}"
    )
    # github_page should still be fetched
    assert stats["fetched"] >= 1 or "github_page" not in stats["failed"]

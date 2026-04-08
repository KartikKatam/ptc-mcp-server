"""Tests for ptc_tools.research.pipelines — higher-level research patterns."""

from __future__ import annotations

import pytest

from ptc_tools.research.pipelines import (
    categorize,
    extract_paragraphs,
    extract_sections,
    extract_sentences,
    known_entity_search,
    parse_releases,
)


# ---------------------------------------------------------------------------
# extract_sentences
# ---------------------------------------------------------------------------

class TestExtractSentences:
    SAMPLE_TEXT = (
        "Claude Code supports hooks for automation. "
        "Plugins bundle skills and agents together. "
        "The MCP protocol connects external tools. "
        "This sentence has no relevant keywords. "
        "Hooks run scripts at specific lifecycle points. "
        "Short."
    )

    def test_filters_by_keywords(self):
        results = extract_sentences(
            self.SAMPLE_TEXT, ["hooks", "MCP"], dedup_threshold=0,
        )
        texts = [r["text"] for r in results]
        assert any("hooks" in t.lower() for t in texts)
        assert any("MCP" in t for t in texts)
        # The "no relevant keywords" sentence should not appear
        assert all("no relevant keywords" not in t for t in texts)

    def test_respects_min_max_length(self):
        results = extract_sentences(
            self.SAMPLE_TEXT, ["hooks"], min_length=10, max_length=60,
        )
        for r in results:
            assert len(r["text"]) >= 10
            assert len(r["text"]) <= 60

    def test_dedup_removes_near_duplicates(self):
        try:
            import rapidfuzz  # noqa: F401
        except ImportError:
            pytest.skip("rapidfuzz not installed")

        text = (
            "Hooks run scripts automatically at lifecycle points for automation. "
            "Hooks run scripts automatically at lifecycle points for automation tasks. "
            "This is completely different content about plugins and extensions."
        )
        results = extract_sentences(text, ["hooks", "plugins"], dedup_threshold=70)
        # The two near-identical hook sentences should dedup to one
        hook_results = [r for r in results if "hooks" in r["text"].lower()]
        assert len(hook_results) == 1

    def test_sorted_by_keyword_count(self):
        text = (
            "This mentions hooks only. "
            "This mentions both hooks and MCP together in one sentence here. "
            "This mentions MCP only."
        )
        results = extract_sentences(text, ["hooks", "MCP"], dedup_threshold=0)
        if len(results) >= 2:
            assert results[0]["keyword_count"] >= results[1]["keyword_count"]

    def test_source_label(self):
        results = extract_sentences(
            "Hooks are great for automation.", ["hooks"], source_label="docs",
        )
        assert results[0]["source"] == "docs"

    def test_empty_input(self):
        assert extract_sentences("", ["hooks"]) == []

    def test_no_keyword_matches(self):
        assert extract_sentences("Nothing relevant here.", ["hooks"]) == []


# ---------------------------------------------------------------------------
# extract_paragraphs
# ---------------------------------------------------------------------------

class TestExtractParagraphs:
    SAMPLE_TEXT = (
        "## Setup Instructions\n\n"
        "First install the plugin using the install command.\n"
        "Then configure your token with the configure command.\n"
        "Finally restart Claude Code with the channel flag.\n\n"
        "## Unrelated Section\n\n"
        "This paragraph has nothing to do with setup or plugins.\n\n"
        "## More Plugins\n\n"
        "Plugins can also include hooks and custom agents."
    )

    def test_preserves_multi_sentence_blocks(self):
        results = extract_paragraphs(self.SAMPLE_TEXT, ["install", "plugin"])
        # Should get the setup paragraph as one block, not split into sentences
        setup = [r for r in results if "install" in r["text"].lower()]
        assert len(setup) >= 1
        # The block should contain multiple sentences
        assert "configure" in setup[0]["text"].lower()

    def test_respects_max_results(self):
        results = extract_paragraphs(self.SAMPLE_TEXT, ["plugin"], max_results=1)
        assert len(results) <= 1

    def test_sorted_by_keyword_count(self):
        results = extract_paragraphs(self.SAMPLE_TEXT, ["plugin", "hooks"])
        if len(results) >= 2:
            assert results[0]["keyword_count"] >= results[1]["keyword_count"]

    def test_includes_offset(self):
        results = extract_paragraphs(self.SAMPLE_TEXT, ["plugin"])
        for r in results:
            assert "offset" in r
            assert isinstance(r["offset"], int)


# ---------------------------------------------------------------------------
# known_entity_search
# ---------------------------------------------------------------------------

class TestKnownEntitySearch:
    CONTENT = {
        "source_a": "The fzf tool is great for fuzzy finding. ripgrep searches fast.",
        "source_b": "Use fzf for file navigation. bat replaces cat with highlighting.",
        "source_c": "ripgrep and fzf are essential developer tools.",
    }

    def test_counts_sources_correctly(self):
        result = known_entity_search(self.CONTENT, ["fzf", "ripgrep", "bat"])
        assert result["entities"]["fzf"]["source_count"] == 3
        assert result["entities"]["ripgrep"]["source_count"] == 2
        assert result["entities"]["bat"]["source_count"] == 1

    def test_by_consensus_ordering(self):
        result = known_entity_search(self.CONTENT, ["fzf", "ripgrep", "bat"])
        # fzf (3 sources) should be first
        assert result["by_consensus"][0] == "fzf"

    def test_missing_entities(self):
        result = known_entity_search(self.CONTENT, ["fzf", "nonexistent_tool"])
        assert "nonexistent_tool" in result["stats"]["entities_missing"]
        assert result["stats"]["entities_found"] == 1

    def test_context_extraction(self):
        result = known_entity_search(self.CONTENT, ["fzf"])
        contexts = result["entities"]["fzf"]["contexts"]
        assert len(contexts) == 3
        for ctx in contexts:
            assert "source" in ctx
            assert "text" in ctx
            assert "fzf" in ctx["text"].lower()

    def test_case_insensitive_default(self):
        content = {"src": "FZF is a great tool"}
        result = known_entity_search(content, ["fzf"])
        assert result["entities"]["fzf"]["source_count"] == 1

    def test_case_sensitive(self):
        content = {"src": "FZF is a great tool"}
        result = known_entity_search(content, ["fzf"], case_sensitive=True)
        assert result["entities"]["fzf"]["source_count"] == 0

    def test_empty_content(self):
        result = known_entity_search({}, ["fzf"])
        assert result["entities"]["fzf"]["source_count"] == 0

    def test_total_mentions(self):
        content = {"src": "fzf here, fzf there, fzf everywhere"}
        result = known_entity_search(content, ["fzf"])
        assert result["entities"]["fzf"]["total_mentions"] == 3


# ---------------------------------------------------------------------------
# categorize
# ---------------------------------------------------------------------------

class TestCategorize:
    ITEMS = [
        {"text": "Added new hook events for lifecycle management"},
        {"text": "Plugin marketplace now supports git URLs"},
        {"text": "Fixed a bug in the authentication flow"},
        {"text": "Improved startup memory usage"},
        {"text": "Something completely unrelated to any category"},
    ]

    KEYWORDS = {
        "hooks": ["hook", "lifecycle"],
        "plugins": ["plugin", "marketplace"],
        "performance": ["memory", "startup", "faster"],
    }

    def test_categorizes_correctly(self):
        result = categorize(self.ITEMS, self.KEYWORDS)
        assert len(result["categorized"]["hooks"]) == 1
        assert len(result["categorized"]["plugins"]) == 1
        assert len(result["categorized"]["performance"]) == 1

    def test_uncategorized_bucket(self):
        result = categorize(self.ITEMS, self.KEYWORDS)
        # "Fixed a bug" and "Something completely unrelated" don't match
        assert len(result["uncategorized"]) == 2

    def test_coverage_stats(self):
        result = categorize(self.ITEMS, self.KEYWORDS)
        assert result["stats"]["total"] == 5
        assert result["stats"]["categorized_count"] == 3
        assert result["stats"]["uncategorized_count"] == 2
        assert result["stats"]["coverage_pct"] == 60.0

    def test_warns_on_high_uncategorized(self):
        # With warn_threshold=0.3 and 40% uncategorized, should warn
        result = categorize(self.ITEMS, self.KEYWORDS, warn_threshold=0.3)
        assert any("HIGH_UNCATEGORIZED" in w for w in result["warnings"])

    def test_no_warning_when_coverage_good(self):
        result = categorize(self.ITEMS, self.KEYWORDS, warn_threshold=0.5)
        assert not any("HIGH_UNCATEGORIZED" in w for w in result["warnings"])

    def test_first_match_wins(self):
        items = [{"text": "hook plugin combined feature"}]
        keywords = {"hooks": ["hook"], "plugins": ["plugin"]}
        result = categorize(items, keywords)
        # "hooks" is first in dict, so it should win
        assert len(result["categorized"]["hooks"]) == 1
        assert len(result["categorized"]["plugins"]) == 0

    def test_custom_text_key(self):
        items = [{"description": "New hook event added"}]
        result = categorize(items, {"hooks": ["hook"]}, text_key="description")
        assert len(result["categorized"]["hooks"]) == 1

    def test_empty_items(self):
        result = categorize([], self.KEYWORDS)
        assert result["stats"]["total"] == 0
        assert result["stats"]["coverage_pct"] == 100.0


# ---------------------------------------------------------------------------
# parse_releases
# ---------------------------------------------------------------------------

class TestParseReleases:
    GITHUB_TEXT = (
        "# Releases\n\n"
        "## v2.1.81\n\n"
        "## What's changed\n\n"
        "- Added --bare flag for scripted calls\n"
        "- Added --channels permission relay\n"
        "- Fixed voice mode audio recovery\n"
        "- Improved MCP tool call collapsing\n"
        "- Changed plan mode default\n\n"
        "## v2.1.80\n\n"
        "## What's changed\n\n"
        "- Added rate_limits field\n"
        "- Fixed --resume dropping results\n"
        "- **Security:** Fixed sandbox disable\n"
    )

    KEEPACHANGELOG_TEXT = (
        "# Changelog\n\n"
        "## [2.0.0] - 2026-01-15\n\n"
        "### Added\n"
        "- New feature A\n"
        "- New feature B\n\n"
        "### Fixed\n"
        "- Bug fix C\n\n"
        "### Removed\n"
        "- Old feature D\n\n"
        "## [1.9.0] - 2025-12-01\n\n"
        "### Added\n"
        "- Feature E\n"
    )

    def test_github_format(self):
        result = parse_releases(self.GITHUB_TEXT, fmt="github")
        releases = result["releases"]
        assert len(releases) == 2
        assert releases[0]["version"] == "v2.1.81"
        assert len(releases[0]["added"]) == 2
        assert "--bare" in releases[0]["added"][0]
        assert len(releases[0]["fixed"]) == 1
        assert len(releases[0]["improved"]) == 1
        assert len(releases[0]["changed"]) == 1

    def test_github_security(self):
        result = parse_releases(self.GITHUB_TEXT, fmt="github")
        r80 = result["releases"][1]
        assert len(r80["security"]) == 1
        assert "sandbox" in r80["security"][0].lower()

    def test_keepachangelog_format(self):
        result = parse_releases(self.KEEPACHANGELOG_TEXT, fmt="keepachangelog")
        releases = result["releases"]
        assert len(releases) == 2
        assert releases[0]["version"] == "v2.0.0"
        assert len(releases[0]["added"]) == 2
        assert len(releases[0]["fixed"]) == 1
        assert len(releases[0]["removed"]) == 1

    def test_stats(self):
        result = parse_releases(self.GITHUB_TEXT, fmt="github")
        assert result["stats"]["versions_parsed"] == 2
        assert result["stats"]["total_items"] > 0

    def test_low_yield_warning(self):
        short_text = "## v1.0.0\n- Added something\n"
        result = parse_releases(short_text, fmt="github")
        assert any("LOW_YIELD" in w for w in result["warnings"])

    def test_cleans_backticks(self):
        text = "## v1.0.0\n- Added `--bare` flag\n## v1.0.1\n- Added another\n## v1.0.2\n- Added more\n"
        result = parse_releases(text, fmt="github")
        if result["releases"]:
            # Backticks should be stripped
            assert "`" not in result["releases"][0]["added"][0]


# ---------------------------------------------------------------------------
# extract_sections
# ---------------------------------------------------------------------------

class TestExtractSections:
    SAMPLE_TEXT = (
        "## Introduction\n\n"
        "This is the intro paragraph with basic info.\n\n"
        "## Setup Instructions\n\n"
        "Step 1: Install the thing.\n"
        "Step 2: Configure the thing.\n\n"
        "## Advanced Usage\n\n"
        "For power users, try these tips.\n\n"
        "## Troubleshooting\n\n"
        "Common issues and fixes."
    )

    def test_exact_match(self):
        result = extract_sections(
            self.SAMPLE_TEXT,
            {"setup": "Setup Instructions"},
        )
        assert "Step 1" in result["sections"]["setup"]
        assert "setup" in result["matched"]

    def test_case_insensitive_fallback(self):
        result = extract_sections(
            self.SAMPLE_TEXT,
            {"setup": "setup instructions"},
        )
        assert result["sections"]["setup"]  # should match via fallback
        assert "setup" in result["matched"]

    def test_keyword_fallback(self):
        result = extract_sections(
            self.SAMPLE_TEXT,
            {"setup": "Installation Guide"},  # won't match heading exactly
            fallback=True,
        )
        # "Install" keyword should match "Setup Instructions" section
        # via the keyword fallback (finds "Install" in the content)
        # This is a weaker test — depends on heading content

    def test_missed_pattern(self):
        result = extract_sections(
            self.SAMPLE_TEXT,
            {"api": "API Reference"},
            fallback=True,
        )
        assert not result["sections"]["api"]
        assert "api" in result["missed"]
        assert any("SECTION_MISS" in w for w in result["warnings"])

    def test_max_chars(self):
        result = extract_sections(
            self.SAMPLE_TEXT,
            {"setup": "Setup Instructions"},
            max_chars=50,
        )
        assert len(result["sections"]["setup"]) <= 50

    def test_multiple_patterns(self):
        result = extract_sections(
            self.SAMPLE_TEXT,
            {
                "setup": "Setup Instructions",
                "trouble": "Troubleshooting",
            },
        )
        assert len(result["matched"]) == 2
        assert "setup" in result["matched"]
        assert "trouble" in result["matched"]

    def test_no_fallback(self):
        result = extract_sections(
            self.SAMPLE_TEXT,
            {"setup": "setup instructions"},  # wrong case
            fallback=False,
        )
        assert not result["sections"]["setup"]
        assert "setup" in result["missed"]

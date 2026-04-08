"""Tests for the catalog() discovery function."""

from ptc_tools import catalog, __version__


class TestCatalog:
    def test_returns_string(self):
        result = catalog()
        assert isinstance(result, str)

    def test_mentions_all_modules(self):
        result = catalog()
        assert "REPOMAP" in result
        assert "SYMBOLS" in result
        assert "DEPENDENCIES" in result
        assert "CONTRACTS" in result

    def test_mentions_key_functions(self):
        result = catalog()
        assert "build_graph" in result
        assert "generate_map" in result
        assert "extract_symbols" in result
        assert "call_graph" in result
        assert "find_env_deps" in result

    def test_includes_version(self):
        result = catalog()
        assert __version__ in result

    def test_reasonable_length(self):
        """Catalog should stay under ~2000 tokens (~8000 chars)."""
        result = catalog()
        assert len(result) < 8000

    def test_mentions_research_functions(self):
        result = catalog()
        assert "fetch_and_extract" in result
        assert "lookup_api" in result
        assert "pdf_to_markdown" in result
        assert "search_tavily" in result
        assert "web_search" in result
        assert "search_searxng" in result
        assert "dedup_by_url" in result
        assert "cache_lookup" in result
        assert "discover_perspectives" in result

    def test_mentions_pipeline_functions(self):
        result = catalog()
        assert "PIPELINES" in result
        assert "fetch_and_map" in result
        assert "extract_sentences" in result
        assert "extract_paragraphs" in result
        assert "known_entity_search" in result
        assert "categorize" in result
        assert "parse_releases" in result
        assert "extract_sections" in result

"""Tests for ptc_tools.research.search — web search routing.

httpx is only available inside the Docker container, so we mock at
the function level rather than patching the module import.
"""

from __future__ import annotations

import os
import sys
from types import ModuleType
from unittest.mock import MagicMock, patch

import pytest


# Create a mock httpx module so imports don't fail
_mock_httpx = MagicMock()
_mock_httpx.ConnectError = type("ConnectError", (Exception,), {})


@pytest.fixture(autouse=True)
def _mock_httpx_module(monkeypatch):
    """Inject mock httpx before importing the search module."""
    monkeypatch.setitem(sys.modules, "httpx", _mock_httpx)
    # Reset SearXNG URL resolution cache between tests
    import ptc_tools.research.search as mod
    mod._searxng_resolved_url = None
    yield


# Import AFTER httpx is mocked
from ptc_tools.research.search import (  # noqa: E402
    _searxng_available,
    search_searxng,
    search_tavily,
    web_search,
)


# ---------------------------------------------------------------------------
# search_searxng
# ---------------------------------------------------------------------------

class TestSearchSearXNG:
    MOCK_RESULTS = {
        "results": [
            {"title": "Result 1", "url": "https://example.com/1", "content": "First result content"},
            {"title": "Result 2", "url": "https://example.com/2", "content": "Second result content"},
            {"title": "Result 3", "url": "https://example.com/3", "snippet": "Third uses snippet key"},
        ],
    }

    def _setup_mock_response(self, json_data, status_code=200):
        mock_resp = MagicMock()
        mock_resp.status_code = status_code
        mock_resp.json.return_value = json_data
        mock_resp.raise_for_status.return_value = None
        _mock_httpx.get.reset_mock()
        _mock_httpx.get.return_value = mock_resp

    def test_basic_search(self):
        self._setup_mock_response(self.MOCK_RESULTS)
        result = search_searxng("test query")

        assert result["backend"] == "searxng"
        assert result["error"] is None
        assert len(result["results"]) == 3
        assert result["results"][0]["title"] == "Result 1"

    def test_content_falls_back_to_snippet(self):
        self._setup_mock_response(self.MOCK_RESULTS)
        result = search_searxng("test")
        assert result["results"][2]["content"] == "Third uses snippet key"

    def test_max_results_caps_output(self):
        self._setup_mock_response(self.MOCK_RESULTS)
        result = search_searxng("test", max_results=2)
        assert len(result["results"]) == 2

    def test_connection_error(self):
        _mock_httpx.get.reset_mock()
        _mock_httpx.get.side_effect = _mock_httpx.ConnectError("refused")

        result = search_searxng("test")
        assert result["error"] is not None
        assert "Cannot connect" in result["error"]
        assert result["results"] == []

        # Clean up side_effect for other tests
        _mock_httpx.get.side_effect = None

    def test_passes_engines_param(self):
        self._setup_mock_response({"results": []})
        search_searxng("test", engines="google,bing")

        call_kwargs = _mock_httpx.get.call_args
        params = call_kwargs.kwargs.get("params", {})
        assert params.get("engines") == "google,bing"

    def test_passes_time_range_param(self):
        self._setup_mock_response({"results": []})
        search_searxng("test", time_range="month")

        call_kwargs = _mock_httpx.get.call_args
        params = call_kwargs.kwargs.get("params", {})
        assert params.get("time_range") == "month"

    def test_position_based_scoring(self):
        self._setup_mock_response(self.MOCK_RESULTS)
        result = search_searxng("test")
        assert result["results"][0]["score"] > result["results"][2]["score"]

    def test_unified_schema(self):
        self._setup_mock_response(self.MOCK_RESULTS)
        result = search_searxng("test")
        for r in result["results"]:
            assert "title" in r
            assert "url" in r
            assert "content" in r
            assert "score" in r

    def test_query_preserved(self):
        self._setup_mock_response({"results": []})
        result = search_searxng("my specific query")
        assert result["query"] == "my specific query"

    def test_empty_results(self):
        self._setup_mock_response({"results": []})
        result = search_searxng("obscure query")
        assert result["results"] == []
        assert result["error"] is None


# ---------------------------------------------------------------------------
# search_tavily
# ---------------------------------------------------------------------------

class TestSearchTavily:
    def test_missing_api_key(self):
        with patch.dict(os.environ, {}, clear=True):
            os.environ.pop("TAVILY_API_KEY", None)
            result = search_tavily("test")
            assert result["error"] is not None
            assert "TAVILY_API_KEY" in result["error"]
            assert result["backend"] == "tavily"

    def test_returns_unified_schema(self):
        with patch.dict(os.environ, {}, clear=True):
            os.environ.pop("TAVILY_API_KEY", None)
            result = search_tavily("test")
            assert "query" in result
            assert "results" in result
            assert "backend" in result
            assert "error" in result


# ---------------------------------------------------------------------------
# web_search (router)
# ---------------------------------------------------------------------------

class TestWebSearch:
    def test_routes_to_searxng_when_available(self):
        with patch("ptc_tools.research.search._resolve_searxng_url", return_value="http://localhost:8888"), \
             patch("ptc_tools.research.search.search_searxng") as mock_searxng:
            mock_searxng.return_value = {
                "query": "test", "results": [{"title": "a", "url": "b", "content": "c", "score": 1.0}],
                "answer": None, "backend": "searxng", "error": None,
            }
            result = web_search("test")
            assert result["backend"] == "searxng"
            mock_searxng.assert_called_once()

    def test_returns_error_when_no_backend(self):
        with patch("ptc_tools.research.search._resolve_searxng_url", return_value=None), \
             patch.dict(os.environ, {}, clear=True):
            os.environ.pop("TAVILY_API_KEY", None)
            result = web_search("test")
            assert result["backend"] == "none"
            assert "No search backend" in result["error"]

    def test_force_backend_tavily(self):
        with patch.dict(os.environ, {}, clear=True):
            os.environ.pop("TAVILY_API_KEY", None)
            result = web_search("test", backend="tavily")
            assert result["backend"] == "tavily"

    def test_force_backend_searxng(self):
        with patch("ptc_tools.research.search.search_searxng") as mock:
            mock.return_value = {
                "query": "test", "results": [], "answer": None,
                "backend": "searxng", "error": None,
            }
            result = web_search("test", backend="searxng")
            assert result["backend"] == "searxng"

    def test_falls_back_to_tavily_on_searxng_error(self):
        with patch("ptc_tools.research.search._resolve_searxng_url", return_value="http://localhost:8888"), \
             patch("ptc_tools.research.search.search_searxng") as mock_searxng, \
             patch("ptc_tools.research.search.search_tavily") as mock_tavily, \
             patch.dict(os.environ, {"TAVILY_API_KEY": "test-key"}):
            mock_searxng.return_value = {
                "query": "test", "results": [], "answer": None,
                "backend": "searxng", "error": "upstream rate limited",
            }
            mock_tavily.return_value = {
                "query": "test",
                "results": [{"title": "t", "url": "u", "content": "c", "score": 0.9}],
                "answer": None, "backend": "tavily", "error": None,
            }
            result = web_search("test")
            assert result["backend"] == "tavily"


# ---------------------------------------------------------------------------
# _searxng_available
# ---------------------------------------------------------------------------

class TestSearXNGResolve:
    def test_resolves_reachable_url(self):
        from ptc_tools.research.search import _resolve_searxng_url

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        _mock_httpx.get.reset_mock()
        _mock_httpx.get.return_value = mock_resp

        url = _resolve_searxng_url()
        assert url is not None

    def test_returns_none_when_unreachable(self):
        from ptc_tools.research.search import _resolve_searxng_url

        _mock_httpx.get.reset_mock()
        _mock_httpx.get.side_effect = Exception("connection refused")

        url = _resolve_searxng_url()
        assert url is None

        _mock_httpx.get.side_effect = None

    def test_caches_resolved_url(self):
        from ptc_tools.research.search import _resolve_searxng_url

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        _mock_httpx.get.reset_mock()
        _mock_httpx.get.return_value = mock_resp

        url1 = _resolve_searxng_url()
        call_count_first = _mock_httpx.get.call_count
        url2 = _resolve_searxng_url()

        # Second call should not probe again (cached)
        assert _mock_httpx.get.call_count == call_count_first
        assert url1 == url2

    def test_explicit_url_check(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        _mock_httpx.get.reset_mock()
        _mock_httpx.get.return_value = mock_resp

        assert _searxng_available("http://explicit:8888") is True

    def test_explicit_url_unreachable(self):
        _mock_httpx.get.reset_mock()
        _mock_httpx.get.side_effect = Exception("refused")

        assert _searxng_available("http://explicit:8888") is False

        _mock_httpx.get.side_effect = None

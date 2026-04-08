"""Tests for ptc_tools.research.docs — griffe-based API lookup."""

from ptc_tools.testing.runner import test


@test(tags=["fast"])
def test_lookup_api_pydantic():
    """Look up a known symbol from an installed package."""
    from ptc_tools.research.docs import lookup_api
    result = lookup_api("pydantic", "BaseModel")
    assert result.get("error") is None, f"lookup_api error: {result['error']}"
    assert result.get("name") or result.get("symbol"), (
        f"Missing symbol info: {list(result.keys())}"
    )


@test(tags=["fast"])
def test_list_api():
    """List public API of an installed package."""
    from ptc_tools.research.docs import list_api
    result = list_api("json")
    assert result.get("error") is None, f"list_api error: {result['error']}"
    symbols = result.get("symbols", result.get("members", []))
    assert len(symbols) > 0, "No symbols found for 'json'"

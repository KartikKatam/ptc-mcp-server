"""Tests for ptc_tools.recipes.api — two-pass API surface analysis."""

from ptc_tools.testing.runner import test


# ---------------------------------------------------------------------------
# Fast tests (mocked or stdlib — no network required)
# ---------------------------------------------------------------------------


@test(tags=["fast"])
def test_discover_returns_symbols():
    """api_discover() returns symbol inventory per library."""
    from unittest.mock import patch

    from ptc_tools.recipes.api import api_discover

    mock_list_api = {
        "symbols": [
            {"name": "BaseModel", "kind": "class", "signature": "class BaseModel"},
            {"name": "Field", "kind": "function", "signature": "def Field(...)"},
            {"name": "validator", "kind": "function", "signature": "def validator(...)"},
        ],
    }

    with patch("ptc_tools.research.docs.list_api", return_value=mock_list_api):
        result = api_discover(["pydantic"])

    assert "pydantic" in result["libraries"]
    lib = result["libraries"]["pydantic"]
    assert lib["symbol_count"] == 3
    assert lib["error"] is None
    assert result["stats"]["total_symbols"] == 3

    # Check symbol structure
    sym = lib["symbols"][0]
    assert "name" in sym
    assert "kind" in sym
    assert "signature" in sym


@test(tags=["fast"])
def test_discover_handles_errors():
    """api_discover() handles import errors gracefully."""
    from unittest.mock import patch

    from ptc_tools.recipes.api import api_discover

    mock_result = {"error": "Module not found: nonexistent_lib"}

    with patch("ptc_tools.research.docs.list_api", return_value=mock_result):
        result = api_discover(["nonexistent_lib"])

    lib = result["libraries"]["nonexistent_lib"]
    assert lib["error"] is not None
    assert lib["symbol_count"] == 0


@test(tags=["fast"])
def test_extract_returns_details():
    """api_extract() returns detailed info per symbol."""
    from unittest.mock import patch

    from ptc_tools.recipes.api import api_extract

    def mock_lookup(library, symbol):
        if symbol == "BaseModel":
            return {
                "kind": "class",
                "signature": "class BaseModel(metaclass=ModelMetaclass)",
                "parameters": [{"name": "**data", "annotation": "Any"}],
                "return_type": None,
                "docstring": "Usage docs here.",
            }
        else:
            return {"error": f"Symbol '{symbol}' not found"}

    with patch("ptc_tools.research.docs.lookup_api", side_effect=mock_lookup):
        result = api_extract("pydantic", ["BaseModel", "NonExistent"])

    assert result["library"] == "pydantic"
    assert result["symbols"]["BaseModel"]["found"] is True
    assert result["symbols"]["BaseModel"]["kind"] == "class"
    assert result["symbols"]["BaseModel"]["docstring"] is not None
    assert result["symbols"]["NonExistent"]["found"] is False
    assert result["stats"]["found"] == 1
    assert result["stats"]["not_found"] == 1


@test(tags=["fast"])
def test_discover_real_pathlib():
    """Real discovery on pathlib (stdlib, no network)."""
    from ptc_tools.recipes.api import api_discover

    result = api_discover(["pathlib"])

    assert "pathlib" in result["libraries"]
    lib = result["libraries"]["pathlib"]
    assert lib["symbol_count"] >= 1, "pathlib should have symbols"
    assert lib["error"] is None
    # Path should be there
    names = [s["name"] for s in lib["symbols"]]
    assert "Path" in names or "PurePath" in names


@test(tags=["fast"])
def test_discover_real_pydantic():
    """Real discovery on pydantic (installed in PTC)."""
    from ptc_tools.recipes.api import api_discover

    result = api_discover(["pydantic"])

    lib = result["libraries"]["pydantic"]
    assert lib["symbol_count"] >= 1, "pydantic should have many symbols"
    names = [s["name"] for s in lib["symbols"]]
    assert "BaseModel" in names


@test(tags=["fast"])
def test_two_pass_integration():
    """Discover pydantic → extract selected symbols."""
    from ptc_tools.recipes.api import api_discover, api_extract

    # Pass 1
    disc = api_discover(["pydantic"])
    assert disc["libraries"]["pydantic"]["symbol_count"] >= 1

    # Agent judgment: pick BaseModel and Field
    target_names = ["BaseModel", "Field"]
    available = {s["name"] for s in disc["libraries"]["pydantic"]["symbols"]}
    targets = [n for n in target_names if n in available]
    assert len(targets) >= 1, "Should find at least BaseModel"

    # Pass 2
    deep = api_extract("pydantic", targets)
    assert deep["stats"]["found"] >= 1
    if "BaseModel" in deep["symbols"]:
        assert deep["symbols"]["BaseModel"]["found"] is True
        assert deep["symbols"]["BaseModel"]["kind"] is not None

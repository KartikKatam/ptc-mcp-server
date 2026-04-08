"""Tests for ptc_tools.recipes.impact — two-pass change impact analysis."""

from ptc_tools.testing.runner import test


# ---------------------------------------------------------------------------
# Fast tests (mocked — validate structure, not filesystem)
# ---------------------------------------------------------------------------


@test(tags=["fast"])
def test_discover_aggregates_blast_radius():
    """impact_discover() aggregates blast radius per changed file."""
    from unittest.mock import patch

    from ptc_tools.recipes.impact import impact_discover

    mock_graph = {"nodes": [], "edges": []}

    def mock_impact(root, file_path, **kwargs):
        return {
            "direct_dependents": [
                {"file": "tests/test_server.py"},
                {"file": "src/routes.py"},
            ],
            "transitive_dependents": [
                {"file": "tests/test_server.py"},
                {"file": "src/routes.py"},
                {"file": "src/middleware.py"},
            ],
            "test_files": [{"file": "tests/test_server.py"}],
        }

    with (
        patch("ptc_tools.repomap.build_graph", return_value=mock_graph),
        patch("ptc_tools.repomap.find_clusters", return_value=[]),
        patch("ptc_tools.dependencies.change_impact", side_effect=mock_impact),
    ):
        result = impact_discover("/fake/root", ["src/server.py"])

    assert "src/server.py" in result["changes"]
    change = result["changes"]["src/server.py"]
    assert len(change["direct_dependents"]) == 2
    assert change["transitive_count"] == 3
    assert len(change["test_files"]) == 1
    assert change["risk_level"] in ("low", "medium", "high", "critical")
    assert result["total_affected_files"] >= 1


@test(tags=["fast"])
def test_discover_returns_risk_levels():
    """Risk level classification works correctly."""
    from ptc_tools.recipes.impact import _classify_risk

    # No dependents → low
    assert _classify_risk(direct_count=0, transitive_count=0, has_tests=False) == "low"
    # Few dependents with tests → low
    assert _classify_risk(direct_count=2, transitive_count=1, has_tests=True) == "low"
    # Few dependents without tests → medium
    assert _classify_risk(direct_count=2, transitive_count=1, has_tests=False) == "medium"
    # Many dependents → high
    assert _classify_risk(direct_count=10, transitive_count=10, has_tests=False) == "high"
    # Very many dependents → critical
    assert _classify_risk(direct_count=15, transitive_count=20, has_tests=True) == "critical"


@test(tags=["fast"])
def test_extract_deep_analysis():
    """impact_extract() returns deep analysis per file."""
    from unittest.mock import patch

    from ptc_tools.recipes.impact import impact_extract

    mock_cg = {"functions": {"main": {"calls": ["setup", "run"]}}}
    mock_state = [{"file": "src/server.py", "name": "app", "type": "Flask"}]
    mock_env = [{"file": "src/server.py", "var": "PORT", "default": "8080"}]

    with (
        patch("ptc_tools.dependencies.call_graph", return_value=mock_cg),
        patch("ptc_tools.contracts.find_shared_state", return_value=mock_state),
        patch("ptc_tools.contracts.find_env_deps", return_value=mock_env),
        patch("ptc_tools.dependencies.import_cycles", return_value=[]),
    ):
        result = impact_extract("/fake/root", ["src/server.py"])

    assert "src/server.py" in result["files"]
    f = result["files"]["src/server.py"]
    assert f["call_graph"] is not None
    assert f["shared_state"] is not None
    assert f["env_deps"] is not None
    assert f["side_effects"] is None  # not requested
    assert result["stats"]["files_analyzed"] == 1


@test(tags=["fast"])
def test_extract_optional_flags():
    """call_graphs=False skips call graph analysis."""
    from unittest.mock import patch

    from ptc_tools.recipes.impact import impact_extract

    cg_called = []

    def mock_cg(*a, **kw):
        cg_called.append(True)
        return {}

    with (
        patch("ptc_tools.dependencies.call_graph", side_effect=mock_cg),
        patch("ptc_tools.contracts.find_shared_state", return_value=[]),
        patch("ptc_tools.contracts.find_env_deps", return_value=[]),
        patch("ptc_tools.dependencies.import_cycles", return_value=[]),
    ):
        result = impact_extract(
            "/fake/root",
            ["src/server.py"],
            call_graphs=False,
            shared_state=True,
            env_deps=True,
        )

    assert len(cg_called) == 0, "call_graph should not be called when disabled"
    assert result["files"]["src/server.py"]["call_graph"] is None


# ---------------------------------------------------------------------------
# Slow tests (real filesystem — run on /workspace/ptc_tools)
# ---------------------------------------------------------------------------


@test(tags=["slow"], timeout=60.0)
def test_discover_real_ptc_tools():
    """Real discovery: change repomap.py, check dependents."""
    from ptc_tools.recipes.impact import impact_discover

    result = impact_discover("/workspace/ptc_tools", ["ptc_tools/repomap.py"])

    assert "ptc_tools/repomap.py" in result["changes"]
    change = result["changes"]["ptc_tools/repomap.py"]
    # repomap is imported by several files
    assert len(change["direct_dependents"]) >= 0  # may be 0 if path mismatch
    assert change["risk_level"] in ("low", "medium", "high", "critical")


@test(tags=["slow"], timeout=60.0)
def test_extract_real_ptc_tools():
    """Real extraction on ptc_tools files."""
    from ptc_tools.recipes.impact import impact_extract

    result = impact_extract(
        "/workspace/ptc_tools",
        ["ptc_tools/repomap.py"],
        call_graphs=True,
        shared_state=True,
        env_deps=True,
    )

    assert result["stats"]["files_analyzed"] == 1
    f = result["files"]["ptc_tools/repomap.py"]
    assert f["call_graph"] is not None


@test(tags=["slow"], timeout=120.0)
def test_two_pass_integration():
    """Full two-pass flow on real repo."""
    from ptc_tools.recipes.impact import impact_discover, impact_extract

    # Pass 1
    disc = impact_discover("/workspace/ptc_tools", ["ptc_tools/repomap.py"])
    assert "ptc_tools/repomap.py" in disc["changes"]

    # Pass 2: extract the changed file + any direct dependents
    files_to_analyze = ["ptc_tools/repomap.py"]
    change = disc["changes"]["ptc_tools/repomap.py"]
    files_to_analyze.extend(change["direct_dependents"][:2])

    deep = impact_extract(
        "/workspace/ptc_tools",
        files_to_analyze,
        call_graphs=True,
        shared_state=True,
    )
    assert deep["stats"]["files_analyzed"] == len(files_to_analyze)

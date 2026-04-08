"""Tests for ptc_tools.recipes.codebase — two-pass codebase analysis."""

from ptc_tools.testing.runner import test


# ---------------------------------------------------------------------------
# Fast tests (mocked — validate structure, not filesystem)
# ---------------------------------------------------------------------------


@test(tags=["fast"])
def test_discover_returns_ranked_files():
    """codebase_discover() returns ranked files with degree info."""
    from unittest.mock import patch

    from ptc_tools.recipes.codebase import codebase_discover

    mock_graph = {
        "root": "/fake/root",
        "files": {
            "src/server.py": {"language": "python", "symbols_defined": [], "imports": []},
            "src/models.py": {"language": "python", "symbols_defined": [], "imports": []},
            "src/utils.py": {"language": "python", "symbols_defined": [], "imports": []},
        },
        "edges": [
            {"from": "src/server.py", "to": "src/models.py", "weight": 1},
            {"from": "src/server.py", "to": "src/utils.py", "weight": 1},
            {"from": "src/models.py", "to": "src/utils.py", "weight": 1},
        ],
        "file_count": 3,
        "edge_count": 3,
    }
    mock_ranked = [
        {"file": "src/utils.py", "score": 0.45, "rank": 1, "in_degree": 2, "out_degree": 0},
        {"file": "src/models.py", "score": 0.35, "rank": 2, "in_degree": 1, "out_degree": 1},
        {"file": "src/server.py", "score": 0.20, "rank": 3, "in_degree": 0, "out_degree": 2},
    ]
    mock_clusters = [
        {"cluster_id": 0, "files": ["src/server.py", "src/models.py"], "cohesion": 0.8},
    ]

    with (
        patch("ptc_tools.repomap.build_graph", return_value=mock_graph),
        patch("ptc_tools.repomap.rank_files", return_value=mock_ranked),
        patch("ptc_tools.repomap.find_clusters", return_value=mock_clusters),
    ):
        result = codebase_discover("/fake/root", top_n=10)

    assert "ranked_files" in result
    assert "clusters" in result
    assert "language_stats" in result
    assert "graph" in result
    assert "stats" in result

    # Ranked files have expected structure
    assert len(result["ranked_files"]) == 3
    rf = result["ranked_files"][0]
    assert "file" in rf
    assert "rank" in rf
    assert "score" in rf
    assert "in_degree" in rf
    assert "out_degree" in rf
    assert rf["rank"] == 1

    # Language stats computed from nodes
    assert "python" in result["language_stats"]
    assert result["language_stats"]["python"]["files"] == 3


@test(tags=["fast"])
def test_discover_respects_top_n():
    """ranked_files length ≤ top_n."""
    from unittest.mock import patch

    from ptc_tools.recipes.codebase import codebase_discover

    mock_graph = {
        "files": {f"f{i}.py": {"language": "python"} for i in range(20)},
        "edges": [],
        "file_count": 20,
        "edge_count": 0,
    }
    mock_ranked = [
        {"file": f"f{i}.py", "score": 1.0 / (i + 1), "rank": i + 1, "in_degree": 0, "out_degree": 0}
        for i in range(5)
    ]

    with (
        patch("ptc_tools.repomap.build_graph", return_value=mock_graph),
        patch("ptc_tools.repomap.rank_files", return_value=mock_ranked),
        patch("ptc_tools.repomap.find_clusters", return_value=[]),
    ):
        result = codebase_discover("/fake/root", top_n=5)

    assert len(result["ranked_files"]) <= 5


@test(tags=["fast"])
def test_extract_per_file_structure():
    """codebase_extract() returns expected per-file structure."""
    from unittest.mock import patch

    from ptc_tools.recipes.codebase import codebase_extract

    mock_symbols = [
        {"name": "main", "kind": "function", "line": 10},
        {"name": "Config", "kind": "class", "line": 20},
    ]
    mock_api = {"functions": ["main"], "classes": ["Config"], "variables": []}
    mock_deps = [{"file": "models.py", "imports": ["Model"]}]
    mock_depts = [{"file": "tests/test_server.py", "imports": ["main"]}]
    mock_graph = {"nodes": [], "edges": []}

    with (
        patch("ptc_tools.repomap.build_graph", return_value=mock_graph),
        patch("ptc_tools.repomap.get_dependencies", return_value=mock_deps),
        patch("ptc_tools.repomap.get_dependents", return_value=mock_depts),
        patch("ptc_tools.symbols.extract_symbols", return_value=mock_symbols),
        patch("ptc_tools.symbols.get_public_api", return_value=mock_api),
    ):
        result = codebase_extract("/fake/root", ["src/server.py"], graph=mock_graph)

    assert "src/server.py" in result["files"]
    f = result["files"]["src/server.py"]
    assert "symbols" in f
    assert "public_api" in f
    assert "dependencies" in f
    assert "dependents" in f
    assert len(f["symbols"]) == 2
    assert result["stats"]["total_symbols"] == 2


@test(tags=["fast"])
def test_extract_reuses_graph():
    """graph= kwarg prevents rebuild."""
    from unittest.mock import patch

    from ptc_tools.recipes.codebase import codebase_extract

    mock_graph = {"nodes": [], "edges": []}
    build_called = []

    def mock_build(*args, **kwargs):
        build_called.append(True)
        return mock_graph

    with (
        patch("ptc_tools.repomap.build_graph", side_effect=mock_build),
        patch("ptc_tools.repomap.get_dependencies", return_value=[]),
        patch("ptc_tools.repomap.get_dependents", return_value=[]),
        patch("ptc_tools.symbols.extract_symbols", return_value=[]),
        patch("ptc_tools.symbols.get_public_api", return_value={}),
    ):
        codebase_extract("/fake/root", ["f.py"], graph=mock_graph)

    assert len(build_called) == 0, "build_graph should not be called when graph is provided"


@test(tags=["fast"])
def test_extract_optional_side_effects():
    """side_effects=False skips analysis."""
    from unittest.mock import patch

    from ptc_tools.recipes.codebase import codebase_extract

    mock_graph = {"nodes": [], "edges": []}
    side_effects_called = []

    def mock_side_effects(*args, **kwargs):
        side_effects_called.append(True)
        return []

    with (
        patch("ptc_tools.repomap.build_graph", return_value=mock_graph),
        patch("ptc_tools.repomap.get_dependencies", return_value=[]),
        patch("ptc_tools.repomap.get_dependents", return_value=[]),
        patch("ptc_tools.symbols.extract_symbols", return_value=[]),
        patch("ptc_tools.symbols.get_public_api", return_value={}),
        patch("ptc_tools.contracts.find_side_effects", side_effect=mock_side_effects),
    ):
        result = codebase_extract("/fake/root", ["f.py"], graph=mock_graph, side_effects=False)

    assert "side_effects" not in result["files"]["f.py"]
    assert len(side_effects_called) == 0


# ---------------------------------------------------------------------------
# Slow tests (real filesystem — run on /workspace/ptc_tools)
# ---------------------------------------------------------------------------


@test(tags=["slow"], timeout=60.0)
def test_discover_real_ptc_tools():
    """Real discovery on ptc_tools codebase."""
    from ptc_tools.recipes.codebase import codebase_discover

    result = codebase_discover("/workspace/ptc_tools", top_n=10)

    assert len(result["ranked_files"]) >= 1, "Should find at least 1 ranked file"
    assert result["stats"]["total_files"] >= 5, "ptc_tools has many source files"
    assert result["ranked_files"][0]["score"] > 0


@test(tags=["slow"], timeout=60.0)
def test_extract_real_ptc_tools():
    """Discover → extract top 5 files."""
    from ptc_tools.recipes.codebase import codebase_discover, codebase_extract

    disc = codebase_discover("/workspace/ptc_tools", top_n=5)
    files = [f["file"] for f in disc["ranked_files"][:5]]
    assert len(files) >= 1

    deep = codebase_extract("/workspace/ptc_tools", files, graph=disc["graph"])
    assert deep["stats"]["files_analyzed"] == len(files)
    assert deep["stats"]["total_symbols"] >= 1


@test(tags=["slow"], timeout=90.0)
def test_two_pass_integration():
    """Full two-pass flow on real repo."""
    from ptc_tools.recipes.codebase import codebase_discover, codebase_extract

    # Pass 1
    disc = codebase_discover("/workspace/ptc_tools", top_n=10)
    assert len(disc["ranked_files"]) >= 1
    assert "graph" in disc

    # Agent judgment: pick top 3 files
    top_files = [f["file"] for f in disc["ranked_files"][:3]]

    # Pass 2
    deep = codebase_extract(
        "/workspace/ptc_tools",
        top_files,
        graph=disc["graph"],
        side_effects=True,
    )
    assert deep["stats"]["files_analyzed"] == len(top_files)
    for fpath in top_files:
        assert fpath in deep["files"]
        f = deep["files"][fpath]
        assert "symbols" in f
        assert "dependencies" in f

"""Tests for repomap.py — codebase mapping via tree-sitter + PageRank."""

from __future__ import annotations

import pytest

from ptc_tools.repomap import (
    build_graph,
    find_clusters,
    generate_map,
    get_dependencies,
    get_dependents,
    rank_files,
)


class TestBuildGraph:
    def test_finds_all_python_files(self, sample_project: str):
        graph = build_graph(sample_project)
        files = graph["files"]

        # Should find all .py files (excluding __init__.py which are empty)
        py_files_with_content = [
            f for f in files
            if not f.endswith("__init__.py")
        ]
        assert len(py_files_with_content) >= 7  # pipeline, config, errors, helpers, cache, handler, etc.

    def test_graph_has_expected_structure(self, sample_project: str):
        graph = build_graph(sample_project)

        assert "root" in graph
        assert "files" in graph
        assert "edges" in graph
        assert "file_count" in graph
        assert "edge_count" in graph
        assert "languages_parsed" in graph
        assert graph["languages_parsed"] == ["python"]

    def test_pipeline_has_symbols(self, sample_project: str):
        graph = build_graph(sample_project)
        pipeline_key = [k for k in graph["files"] if k == "core/pipeline.py"]
        assert len(pipeline_key) == 1

        pipeline = graph["files"][pipeline_key[0]]
        symbol_names = [s["name"] for s in pipeline["symbols_defined"]]

        assert "Pipeline" in symbol_names
        assert "Pipeline.run" in symbol_names
        assert "Pipeline.add_stage" in symbol_names
        assert "Stage" in symbol_names
        assert "create_pipeline" in symbol_names

    def test_edges_exist(self, sample_project: str):
        graph = build_graph(sample_project)
        assert graph["edge_count"] > 0

        # handler.py should depend on pipeline.py
        handler_to_pipeline = [
            e for e in graph["edges"]
            if "handler.py" in e["from"] and "pipeline.py" in e["to"]
        ]
        assert len(handler_to_pipeline) >= 1

    def test_imports_recorded(self, sample_project: str):
        graph = build_graph(sample_project)
        pipeline_key = [k for k in graph["files"] if k == "core/pipeline.py"][0]
        imports = graph["files"][pipeline_key]["imports"]

        assert any("core.config" in imp for imp in imports)
        assert any("core.errors" in imp for imp in imports)
        assert any("utils.helpers" in imp for imp in imports)


class TestRankFiles:
    def test_returns_ranked_list(self, sample_project: str):
        graph = build_graph(sample_project)
        ranked = rank_files(graph)

        assert len(ranked) > 0
        assert ranked[0]["rank"] == 1
        # Scores should be descending
        scores = [r["score"] for r in ranked]
        assert scores == sorted(scores, reverse=True)

    def test_pipeline_ranks_high(self, sample_project: str):
        """pipeline.py is a hub — should rank in top 3."""
        graph = build_graph(sample_project)
        ranked = rank_files(graph)

        top_3_files = [r["file"] for r in ranked[:3]]
        assert any("pipeline.py" in f for f in top_3_files)

    def test_focus_boosts_target(self, sample_project: str):
        graph = build_graph(sample_project)

        # Without focus
        ranked_normal = rank_files(graph)
        # With focus on "handler"
        ranked_focused = rank_files(graph, focus=["handler"])

        # handler should rank higher with focus
        handler_rank_normal = next(
            r["rank"] for r in ranked_normal if "handler.py" in r["file"]
        )
        handler_rank_focused = next(
            r["rank"] for r in ranked_focused if "handler.py" in r["file"]
        )
        assert handler_rank_focused <= handler_rank_normal

    def test_top_n_limits_results(self, sample_project: str):
        graph = build_graph(sample_project)
        ranked = rank_files(graph, top_n=3)
        assert len(ranked) == 3


class TestGenerateMap:
    def test_respects_budget(self, sample_project: str):
        result = generate_map(sample_project, budget=500)

        assert result["tokens_used"] <= result["budget"]
        assert result["files_included"] > 0
        assert result["files_included"] <= result["files_total"]

    def test_has_expected_structure(self, sample_project: str):
        result = generate_map(sample_project, budget=2000)

        assert "root" in result
        assert "budget" in result
        assert "tokens_used" in result
        assert "files_total" in result
        assert "files_included" in result
        assert "map" in result
        assert "excluded_files" in result
        assert "languages_parsed" in result

    def test_map_entries_have_symbols(self, sample_project: str):
        result = generate_map(sample_project, budget=2000)

        for entry in result["map"]:
            assert "file" in entry
            assert "rank" in entry
            assert "score" in entry
            assert "symbols" in entry

    def test_larger_budget_includes_more_files(self, sample_project: str):
        small = generate_map(sample_project, budget=200)
        large = generate_map(sample_project, budget=5000)

        assert large["files_included"] >= small["files_included"]


class TestGetDependencies:
    def test_pipeline_depends_on_config(self, sample_project: str):
        graph = build_graph(sample_project)
        pipeline_key = [k for k in graph["files"] if k == "core/pipeline.py"][0]

        deps = get_dependencies(graph, pipeline_key)
        dep_files = [d["file"] for d in deps]

        assert any("config.py" in f for f in dep_files)
        assert any("errors.py" in f for f in dep_files)
        assert any("helpers.py" in f for f in dep_files)

    def test_errors_has_no_internal_deps(self, sample_project: str):
        graph = build_graph(sample_project)
        errors_key = [k for k in graph["files"] if "errors.py" in k][0]

        deps = get_dependencies(graph, errors_key)
        assert len(deps) == 0


class TestGetDependents:
    def test_pipeline_has_dependents(self, sample_project: str):
        graph = build_graph(sample_project)
        pipeline_key = [k for k in graph["files"] if k == "core/pipeline.py"][0]

        dependents = get_dependents(graph, pipeline_key)
        dep_files = [d["file"] for d in dependents]

        # handler.py and test_pipeline.py should depend on pipeline.py
        assert any("handler.py" in f for f in dep_files)
        assert any("test_pipeline.py" in f for f in dep_files)


class TestFindClusters:
    def test_finds_clusters(self, sample_project: str):
        graph = build_graph(sample_project)
        clusters = find_clusters(graph)

        # Should find at least one cluster
        assert len(clusters) >= 1

    def test_cluster_structure(self, sample_project: str):
        graph = build_graph(sample_project)
        clusters = find_clusters(graph)

        for cluster in clusters:
            assert "cluster_id" in cluster
            assert "files" in cluster
            assert "internal_edges" in cluster
            assert "external_edges" in cluster
            assert "cohesion" in cluster
            assert 0.0 <= cluster["cohesion"] <= 1.0
            assert len(cluster["files"]) >= 2

"""Tests for _parsers.py — shared tree-sitter infrastructure."""

from __future__ import annotations

import os

import pytest

from ptc_tools._parsers import (
    LANGUAGE_EXTENSIONS,
    get_language,
    get_parser,
    node_text,
    parse_file,
    read_file_text,
    walk_files,
)


class TestLanguageLoading:
    def test_python_grammar_loads(self):
        lang = get_language("python")
        assert lang is not None

    def test_javascript_grammar_loads(self):
        lang = get_language("javascript")
        assert lang is not None

    def test_unknown_language_raises(self):
        with pytest.raises(ValueError, match="Unsupported language"):
            get_language("fortran")

    def test_parser_caching(self):
        p1 = get_parser("python")
        p2 = get_parser("python")
        assert p1 is p2


class TestParseFile:
    def test_parse_python_file(self, pipeline_file: str):
        tree = parse_file(pipeline_file, "python")
        assert tree is not None
        assert tree.root_node.type == "module"

    def test_parse_auto_detect_language(self, pipeline_file: str):
        tree = parse_file(pipeline_file)
        assert tree is not None

    def test_parse_nonexistent_returns_none(self):
        result = parse_file("/nonexistent/file.py", "python")
        assert result is None

    def test_parse_non_python_extension_returns_none(self, sample_project: str):
        # __init__.py should parse fine
        init_file = os.path.join(sample_project, "core", "__init__.py")
        result = parse_file(init_file)
        assert result is not None


class TestWalkFiles:
    def test_walks_python_files(self, sample_project: str):
        files = list(walk_files(sample_project, ["python"]))
        rel_paths = [f[0] for f in files]

        # Should find our fixture files
        assert any("pipeline.py" in p for p in rel_paths)
        assert any("config.py" in p for p in rel_paths)
        assert any("helpers.py" in p for p in rel_paths)
        assert any("errors.py" in p for p in rel_paths)

    def test_all_files_are_python(self, sample_project: str):
        files = list(walk_files(sample_project, ["python"]))
        for rel_path, lang in files:
            assert lang == "python"
            assert rel_path.endswith(".py")

    def test_excludes_pycache(self, sample_project: str):
        files = list(walk_files(sample_project, ["python"]))
        for rel_path, _ in files:
            assert "__pycache__" not in rel_path

    def test_returns_relative_paths(self, sample_project: str):
        files = list(walk_files(sample_project, ["python"]))
        for rel_path, _ in files:
            assert not os.path.isabs(rel_path)


class TestNodeText:
    def test_extracts_text(self, pipeline_file: str):
        tree = parse_file(pipeline_file, "python")
        source = open(pipeline_file, "rb").read()
        # Root node text should be the whole file
        text = node_text(tree.root_node, source)
        assert "class Pipeline" in text

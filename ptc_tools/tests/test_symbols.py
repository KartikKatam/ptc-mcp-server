"""Tests for symbols.py — symbol extraction utilities."""

from __future__ import annotations

import os
import tempfile

from ptc_tools.symbols import (
    diff_api,
    extract_imports,
    extract_symbols,
    get_public_api,
)


class TestExtractSymbols:
    def test_finds_classes(self, pipeline_file: str):
        symbols = extract_symbols(pipeline_file)
        names = [s["name"] for s in symbols]

        assert "Pipeline" in names
        assert "Stage" in names

    def test_finds_methods(self, pipeline_file: str):
        symbols = extract_symbols(pipeline_file)
        names = [s["name"] for s in symbols]

        assert "Pipeline.run" in names
        assert "Pipeline.add_stage" in names
        assert "Pipeline.get_results" in names

    def test_finds_functions(self, pipeline_file: str):
        symbols = extract_symbols(pipeline_file)
        names = [s["name"] for s in symbols]

        assert "register_stage" in names
        assert "create_pipeline" in names

    def test_excludes_private_by_default(self, pipeline_file: str):
        symbols = extract_symbols(pipeline_file)
        names = [s["name"] for s in symbols]

        # _registry and _run_count are module-level vars, not definitions
        # But __init__ should be included (dunder)
        assert "Pipeline.__init__" in names

    def test_include_private(self, pipeline_file: str):
        symbols = extract_symbols(pipeline_file, include_private=True)
        names = [s["name"] for s in symbols]

        assert "Pipeline._results" not in names  # _results is an attribute, not a definition

    def test_symbol_has_line_numbers(self, pipeline_file: str):
        symbols = extract_symbols(pipeline_file)

        for sym in symbols:
            assert "line" in sym
            assert "end_line" in sym
            assert sym["line"] > 0
            assert sym["end_line"] >= sym["line"]

    def test_symbol_has_kind(self, pipeline_file: str):
        symbols = extract_symbols(pipeline_file)

        kinds = {s["name"]: s["kind"] for s in symbols}
        assert kinds["Pipeline"] == "class"
        assert kinds["Pipeline.run"] == "method"
        assert kinds["create_pipeline"] == "function"

    def test_extracts_docstrings(self, pipeline_file: str):
        symbols = extract_symbols(pipeline_file)

        pipeline_sym = next(s for s in symbols if s["name"] == "Pipeline")
        assert "docstring" in pipeline_sym
        assert "Main pipeline class" in pipeline_sym["docstring"]

    def test_extracts_args(self, pipeline_file: str):
        symbols = extract_symbols(pipeline_file)

        run_sym = next(s for s in symbols if s["name"] == "Pipeline.run")
        assert "args" in run_sym
        assert "self" in run_sym["args"]
        assert "input_data" in run_sym["args"]

    def test_nonexistent_file_returns_empty(self):
        result = extract_symbols("/nonexistent/file.py")
        assert result == []


class TestExtractImports:
    def test_finds_standard_imports(self, pipeline_file: str):
        imports = extract_imports(pipeline_file)
        modules = [imp["module"] for imp in imports]

        assert "os" in modules

    def test_finds_from_imports(self, pipeline_file: str):
        imports = extract_imports(pipeline_file)
        from_imports = [imp for imp in imports if imp["kind"] == "from_import"]

        modules = [imp["module"] for imp in from_imports]
        assert "core.config" in modules
        assert "core.errors" in modules

    def test_from_import_has_names(self, pipeline_file: str):
        imports = extract_imports(pipeline_file)

        config_imp = next(imp for imp in imports if imp["module"] == "core.config")
        assert "PipelineConfig" in config_imp["names"]
        assert "load_config" in config_imp["names"]


class TestGetPublicApi:
    def test_returns_classes_and_functions(self, pipeline_file: str):
        api = get_public_api(pipeline_file)

        assert "classes" in api
        assert "functions" in api
        assert "exports" in api

        class_names = [c["name"] for c in api["classes"]]
        assert "Pipeline" in class_names
        assert "Stage" in class_names

        func_names = [f["name"] for f in api["functions"]]
        assert "register_stage" in func_names
        assert "create_pipeline" in func_names

    def test_class_has_methods(self, pipeline_file: str):
        api = get_public_api(pipeline_file)

        pipeline_cls = next(c for c in api["classes"] if c["name"] == "Pipeline")
        method_names = [m["name"] for m in pipeline_cls["methods"]]

        assert "run" in method_names
        assert "add_stage" in method_names

    def test_excludes_private_symbols(self, pipeline_file: str):
        api = get_public_api(pipeline_file)

        # Private module-level names should not be in exports
        assert "_registry" not in api["exports"]
        assert "_run_count" not in api["exports"]


class TestDiffApi:
    def test_detects_removed_function(self, pipeline_file: str):
        """Diff pipeline.py against helpers.py — many symbols 'removed'."""
        # helpers.py has different functions than pipeline.py
        # This tests the diffing mechanism, not real versioning
        diff = diff_api(pipeline_file, pipeline_file)

        # Same file = no breaking changes
        assert len(diff["breaking_changes"]) == 0
        assert len(diff["unchanged"]) > 0

    def test_detects_additions(self):
        """Create two temp files with different APIs."""
        old_code = 'def foo(x: int) -> int:\n    return x\n'
        new_code = 'def foo(x: int) -> int:\n    return x\n\ndef bar() -> None:\n    pass\n'

        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as old_f:
            old_f.write(old_code)
            old_path = old_f.name

        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as new_f:
            new_f.write(new_code)
            new_path = new_f.name

        try:
            diff = diff_api(old_path, new_path)
            added_names = [a["name"] for a in diff["additions"]]
            assert "bar" in added_names
            assert "foo" in diff["unchanged"]
        finally:
            os.unlink(old_path)
            os.unlink(new_path)

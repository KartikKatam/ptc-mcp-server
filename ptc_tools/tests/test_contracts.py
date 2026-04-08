"""Tests for contracts.py — implicit contract detection."""

from __future__ import annotations

from ptc_tools.contracts import (
    find_env_deps,
    find_init_ordering,
    find_shared_state,
    find_side_effects,
)


class TestFindEnvDeps:
    def test_finds_os_environ(self, sample_project: str):
        deps = find_env_deps(sample_project)
        env_vars = [d for d in deps if d["kind"] == "env_var"]
        var_names = [d["name"] for d in env_vars]

        # config.py uses os.environ.get and os.getenv
        assert "PIPELINE_MAX_RETRIES" in var_names
        assert "PIPELINE_TIMEOUT" in var_names
        assert "OUTPUT_DIR" in var_names

    def test_finds_env_var_in_pipeline(self, sample_project: str):
        deps = find_env_deps(sample_project)
        pipeline_deps = [d for d in deps if "pipeline.py" in d["file"]]
        var_names = [d["name"] for d in pipeline_deps if d["kind"] == "env_var"]

        assert "PIPELINE_LOG" in var_names

    def test_detects_has_default(self, sample_project: str):
        deps = find_env_deps(sample_project)

        # os.environ.get("PIPELINE_MAX_RETRIES", "3") has a default
        max_retries = next(
            (d for d in deps if d.get("name") == "PIPELINE_MAX_RETRIES"), None
        )
        assert max_retries is not None
        assert max_retries["has_default"] is True

    def test_finds_platform_check(self, sample_project: str):
        deps = find_env_deps(sample_project)
        platform_deps = [d for d in deps if d["kind"] == "platform_check"]

        assert len(platform_deps) >= 1
        assert any("sys.platform" in d.get("expression", "") for d in platform_deps)

    def test_finds_path_home(self, sample_project: str):
        deps = find_env_deps(sample_project)
        path_deps = [d for d in deps if d["kind"] == "path_home"]

        assert len(path_deps) >= 1


class TestFindSharedState:
    def test_finds_module_level_dict(self, sample_project: str):
        state = find_shared_state(sample_project)
        dicts = [s for s in state if s.get("type") == "dict"]
        dict_names = [s["name"] for s in dicts]

        # pipeline.py has _registry: dict = {}
        assert "_registry" in dict_names
        # cache.py has _cache: dict = {}
        assert "_cache" in dict_names

    def test_finds_singleton(self, sample_project: str):
        state = find_shared_state(sample_project)
        singletons = [s for s in state if s["kind"] == "singleton"]

        assert len(singletons) >= 1
        assert any(s["name"] == "CacheManager" for s in singletons)

    def test_finds_global_usage(self, sample_project: str):
        state = find_shared_state(sample_project)
        globals_used = [s for s in state if s["kind"] == "global_usage"]
        global_names = [s["name"] for s in globals_used]

        # pipeline.py uses `global _run_count`
        assert "_run_count" in global_names


class TestFindInitOrdering:
    def test_detects_import_time_side_effects(self, sample_project: str):
        result = find_init_ordering(sample_project)

        assert "modules_with_import_side_effects" in result
        assert "safe_modules" in result

        # config.py has module-level: _default_config = load_config()
        affected_files = [
            m["file"] for m in result["modules_with_import_side_effects"]
        ]
        assert any("config.py" in f for f in affected_files)

    def test_safe_modules_identified(self, sample_project: str):
        result = find_init_ordering(sample_project)

        # errors.py and helpers.py should be safe (no import-time side effects)
        safe = result["safe_modules"]
        assert any("errors.py" in f for f in safe)
        assert any("helpers.py" in f for f in safe)


class TestFindSideEffects:
    def test_pipeline_run_is_impure(self, pipeline_file: str):
        effects = find_side_effects(pipeline_file)

        run_fn = next((e for e in effects if e["name"] == "run"), None)
        assert run_fn is not None
        assert run_fn["classification"] == "impure"

        effect_kinds = [e["kind"] for e in run_fn["side_effects"]]
        assert "state_mutation" in effect_kinds or "global_mutation" in effect_kinds

    def test_helpers_are_pure(self, helpers_file: str):
        effects = find_side_effects(helpers_file)

        for fn in effects:
            assert fn["classification"] == "pure", (
                f"{fn['name']} should be pure but has effects: {fn['side_effects']}"
            )

    def test_get_results_is_pure(self, pipeline_file: str):
        effects = find_side_effects(pipeline_file)

        get_results = next(
            (e for e in effects if e["name"] == "get_results"), None
        )
        assert get_results is not None
        assert get_results["classification"] == "pure"

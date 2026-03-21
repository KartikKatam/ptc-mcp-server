#!/usr/bin/env python3
"""Tests for benchmark instrumentation fixes (Track 0).

Run: python3 -m pytest scripts/test_instrumentation.py -v
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
BENCHMARK_ROOT = SCRIPTS_DIR.parent
HOOKS_DIR = BENCHMARK_ROOT / "hooks"


# ── Test 1: Hook output capture ────────────────────────────────


class TestHookOutputCapture:
    """Verify PostToolUse hook correctly reads tool_response (not tool_output)."""

    def test_tool_response_dict_captured(self, tmp_path: Path) -> None:
        """Hook should capture tool_response when it's a dict."""
        state_file = tmp_path / ".benchmark_state.json"
        state_file.write_text(json.dumps({"agent": "test-agent", "task_id": "1"}))
        log_dir = tmp_path / "logs"
        log_dir.mkdir()

        hook_payload = {
            "tool_name": "Read",
            "tool_input": {"file_path": "/some/file.py"},
            "tool_response": {"content": "x = 1\ny = 2\n", "lines": 2},
        }

        # Run the hook script with the payload on stdin
        result = subprocess.run(
            [sys.executable, str(HOOKS_DIR / "benchmark_post_tool.py")],
            input=json.dumps(hook_payload),
            capture_output=True,
            text=True,
            cwd=str(tmp_path),
        )
        assert result.returncode == 0

        log_file = log_dir / "test-agent.jsonl"
        assert log_file.exists(), "Log file should be created"

        entry = json.loads(log_file.read_text().strip())
        assert entry["output_size_chars"] > 0, "output_size_chars should be > 0 for dict response"
        assert entry["tool_name"] == "Read"
        assert entry["task_id"] == "1"

    def test_tool_response_string_captured(self, tmp_path: Path) -> None:
        """Hook should capture tool_response when it's a string."""
        state_file = tmp_path / ".benchmark_state.json"
        state_file.write_text(json.dumps({"agent": "test-agent", "task_id": "2"}))
        log_dir = tmp_path / "logs"
        log_dir.mkdir()

        hook_payload = {
            "tool_name": "Grep",
            "tool_input": {"pattern": "def foo"},
            "tool_response": "file.py:10: def foo():\nfile.py:20: def foobar():",
        }

        result = subprocess.run(
            [sys.executable, str(HOOKS_DIR / "benchmark_post_tool.py")],
            input=json.dumps(hook_payload),
            capture_output=True,
            text=True,
            cwd=str(tmp_path),
        )
        assert result.returncode == 0

        log_file = log_dir / "test-agent.jsonl"
        entry = json.loads(log_file.read_text().strip())
        assert entry["output_size_chars"] > 0

    def test_no_state_file_exits_silently(self, tmp_path: Path) -> None:
        """Hook should exit silently when no .benchmark_state.json exists."""
        result = subprocess.run(
            [sys.executable, str(HOOKS_DIR / "benchmark_post_tool.py")],
            input=json.dumps({"tool_name": "Read", "tool_input": {}, "tool_response": "data"}),
            capture_output=True,
            text=True,
            cwd=str(tmp_path),
        )
        # Should exit 0 (silently)
        assert result.returncode == 0


# ── Test 2: PTC helper paths ──────────────────────────────────


class TestPTCHelperPaths:
    """Verify PTC helpers resolve target-codebase/ paths correctly."""

    def test_read_file_with_target_codebase_prefix(self) -> None:
        """read_file("target-codebase/producer/config.py") should work."""
        sys.path.insert(0, str(SCRIPTS_DIR))
        import ptc_wrapper
        import asyncio

        # This should NOT double-path
        content = asyncio.run(ptc_wrapper.read_file("target-codebase/producer/config.py"))
        assert "ProducerConfig" in content, "Should find ProducerConfig in config.py"

    def test_list_files_with_target_codebase_prefix(self) -> None:
        """list_files with target-codebase path should work."""
        sys.path.insert(0, str(SCRIPTS_DIR))
        import ptc_wrapper
        import asyncio

        files = asyncio.run(ptc_wrapper.list_files("*.py", "target-codebase/producer"))
        assert len(files) > 0, "Should find .py files in producer/"

    def test_search_code_with_target_codebase_prefix(self) -> None:
        """search_code in target-codebase/ should work."""
        sys.path.insert(0, str(SCRIPTS_DIR))
        import ptc_wrapper
        import asyncio

        results = asyncio.run(ptc_wrapper.search_code("class ProducerConfig", "target-codebase/producer"))
        assert len(results) > 0, "Should find ProducerConfig"


# ── Test 3: Task segmentation ─────────────────────────────────


class TestTaskSegmentation:
    """Verify log entries with task_id segment correctly."""

    def test_segment_by_task_id(self) -> None:
        """Entries with task_id should segment into per-task groups."""
        sys.path.insert(0, str(SCRIPTS_DIR))
        from score_benchmark import segment_log_by_task

        entries = [
            {"task_id": "1", "tool_name": "Read", "ts": "2025-01-01T00:00:00"},
            {"task_id": "1", "tool_name": "Read", "ts": "2025-01-01T00:00:01"},
            {"task_id": "2", "tool_name": "Grep", "ts": "2025-01-01T00:00:02"},
            {"task_id": "2", "tool_name": "Write", "ts": "2025-01-01T00:00:03"},
            {"task_id": "3", "tool_name": "Read", "ts": "2025-01-01T00:00:04"},
        ]

        segments = segment_log_by_task(entries, "ptc")
        assert "1" in segments
        assert "2" in segments
        assert "3" in segments
        assert len(segments["1"]) == 2
        assert len(segments["2"]) == 2
        assert len(segments["3"]) == 1


# ── Test 4: Namespace persistence ─────────────────────────────


class TestNamespacePersistence:
    """Verify PTC namespace persists between calls."""

    def test_variables_persist(self) -> None:
        """Variables set in one execute_code call should be available in the next."""
        sys.path.insert(0, str(SCRIPTS_DIR))
        import ptc_wrapper

        agent_id = "test-persistence"
        # Clean up any previous state
        ns_file = ptc_wrapper.NAMESPACE_DIR / f"{agent_id}.pkl"
        if ns_file.exists():
            ns_file.unlink()

        # First call: set a variable
        out1 = ptc_wrapper.execute_code("test_var = 42\nprint('set')", agent_id)
        assert "set" in out1

        # Second call: read the variable
        out2 = ptc_wrapper.execute_code("print(f'value={test_var}')", agent_id)
        assert "value=42" in out2

        # Clean up
        if ns_file.exists():
            ns_file.unlink()


# ── Test 5: Python escape detection ───────────────────────────


class TestPythonEscapeDetection:
    """Verify scorer detects python3 -c usage via Bash."""

    def test_detects_python3_c(self) -> None:
        """Should detect python3 -c in Bash commands."""
        sys.path.insert(0, str(SCRIPTS_DIR))
        from score_benchmark import detect_python_escape

        entries = [
            {"tool_name": "Read", "tool_input_summary": {}},
            {"tool_name": "Bash", "tool_input_summary": {"command": "python3 -c 'import ast; print(1)'"}},
        ]
        assert detect_python_escape(entries) is True

    def test_ignores_non_python_bash(self) -> None:
        """Should not flag normal Bash usage."""
        sys.path.insert(0, str(SCRIPTS_DIR))
        from score_benchmark import detect_python_escape

        entries = [
            {"tool_name": "Bash", "tool_input_summary": {"command": "wc -l target-codebase/producer/config.py"}},
        ]
        assert detect_python_escape(entries) is False

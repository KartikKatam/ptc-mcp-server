#!/usr/bin/env python3
"""SessionStart hook — verifies benchmark environment.

Checks that required files exist and prints status.
No env var manipulation needed — agent detection is file-based.
"""
from __future__ import annotations

import json
from pathlib import Path


def main() -> None:
    root = Path.cwd()

    # Check key files
    state_file = root / ".benchmark_state.json"
    gt_dir = root / "ground_truth"
    target = root / "target-codebase"

    status = []

    if state_file.exists():
        try:
            state = json.loads(state_file.read_text(encoding="utf-8"))
            status.append(f"Benchmark state: agent={state.get('agent', 'none')}, task={state.get('task_id', 'none')}")
        except (json.JSONDecodeError, OSError):
            status.append("Benchmark state: INVALID (could not parse .benchmark_state.json)")
    else:
        status.append("Benchmark state: not started (no .benchmark_state.json)")

    gt_count = len(list(gt_dir.glob("task_*_ground_truth.json"))) if gt_dir.exists() else 0
    status.append(f"Ground truth: {gt_count}/7 files")

    py_count = len(list(target.rglob("*.py"))) if target.exists() else 0
    status.append(f"Target codebase: {py_count} Python files")

    # Output as JSON for hook system
    result = {"status": "success", "message": " | ".join(status)}
    print(json.dumps(result))


if __name__ == "__main__":
    main()

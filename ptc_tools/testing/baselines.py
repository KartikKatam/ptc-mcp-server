"""Timing baseline management — save, load, compare for regression detection."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ptc_tools.testing.runner import TestResult

_BASELINE_PATH = Path(__file__).parent / "baselines.json"
_TMP_BASELINE_DIR = Path("/tmp/ptc_benchmarks")
_REGRESSION_THRESHOLD = 2.0  # flag if actual > 2x baseline


def load_baselines() -> dict[str, dict]:
    """Load committed timing baselines."""
    if _BASELINE_PATH.exists():
        try:
            return json.loads(_BASELINE_PATH.read_text())
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def compare_baselines(results: list[TestResult]) -> dict:
    """Compare test results against saved baselines.

    Returns:
        {"regressions": [{test, baseline_ms, actual_ms, ratio}],
         "regression_count": int}
    """
    baselines = load_baselines()
    if not baselines:
        return {"regressions": [], "regression_count": 0,
                "note": "No baselines saved yet"}

    regressions = []
    for r in results:
        key = f"{r.module}.{r.test_name}"
        if key in baselines and r.status == "pass":
            baseline_ms = baselines[key].get("time_ms", 0)
            if baseline_ms > 0:
                ratio = r.time_ms / baseline_ms
                if ratio > _REGRESSION_THRESHOLD:
                    regressions.append({
                        "test": key,
                        "baseline_ms": round(baseline_ms, 1),
                        "actual_ms": round(r.time_ms, 1),
                        "ratio": round(ratio, 2),
                    })

    return {"regressions": regressions, "regression_count": len(regressions)}


def save_baselines(results: list[TestResult]) -> str:
    """Save passing test timings as new baseline.

    Writes to /tmp/ptc_benchmarks/baselines.json. Copy to the package
    source and rebuild image to commit as the official baseline.

    Returns:
        Path to saved baseline file.
    """
    _TMP_BASELINE_DIR.mkdir(parents=True, exist_ok=True)

    data: dict[str, dict] = {}
    for r in results:
        if r.status == "pass":
            data[f"{r.module}.{r.test_name}"] = {
                "time_ms": round(r.time_ms, 1),
                "saved_at": time.time(),
            }

    path = _TMP_BASELINE_DIR / "baselines.json"
    path.write_text(json.dumps(data, indent=2))
    return str(path)

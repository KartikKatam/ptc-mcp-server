"""Test runner — discovery, execution, timing, retry, JSON reporting.

Tests are plain functions decorated with @test(). The runner discovers
all test_*.py modules in the suites/ package, collects decorated functions,
and executes them with structured reporting.
"""

from __future__ import annotations

import importlib
import io
import json
import pkgutil
import sys
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Callable

# ---------------------------------------------------------------------------
# Test case registration
# ---------------------------------------------------------------------------

@dataclass
class TestCase:
    name: str
    module: str
    func: Callable[[], None]
    tags: list[str] = field(default_factory=lambda: ["fast"])
    timeout: float = 30.0
    expected_failure: bool = False
    rate_limit_delay: float = 0.0


_REGISTRY: list[TestCase] = []
_discovered = False


def test(
    *,
    tags: list[str] | None = None,
    timeout: float = 30.0,
    expected_failure: bool = False,
    rate_limit_delay: float = 0.0,
) -> Callable:
    """Decorator to register a test case.

    Args:
        tags: ["fast"], ["network"], ["slow"], or combinations.
        timeout: Per-test timeout in seconds.
        expected_failure: If True, failure counts as xfail (not fail).
        rate_limit_delay: Sleep this many seconds before running (e.g., 3.0 for arxiv).
    """
    def decorator(fn: Callable[[], None]) -> Callable[[], None]:
        # Derive module name from function's module path
        # "ptc_tools.testing.suites.test_papers" → "papers"
        mod_name = fn.__module__.rsplit(".", 1)[-1]
        if mod_name.startswith("test_"):
            mod_name = mod_name[5:]

        _REGISTRY.append(TestCase(
            name=fn.__name__,
            module=mod_name,
            func=fn,
            tags=tags or ["fast"],
            timeout=timeout,
            expected_failure=expected_failure,
            rate_limit_delay=rate_limit_delay,
        ))
        return fn
    return decorator


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------

def _discover() -> None:
    """Import all test modules from suites/ to populate _REGISTRY."""
    global _discovered  # noqa: PLW0603
    if _discovered:
        return
    _discovered = True

    from ptc_tools.testing import suites
    for _importer, modname, _ispkg in pkgutil.iter_modules(suites.__path__):
        if modname.startswith("test_"):
            try:
                importlib.import_module(f"ptc_tools.testing.suites.{modname}")
            except Exception as e:
                # Register a synthetic failing test for import errors
                _REGISTRY.append(TestCase(
                    name=f"IMPORT_ERROR_{modname}",
                    module=modname.removeprefix("test_"),
                    func=lambda e=e: (_ for _ in ()).throw(ImportError(str(e))),
                    tags=["fast"],
                ))


# ---------------------------------------------------------------------------
# Execution
# ---------------------------------------------------------------------------

_MAX_OUTPUT_CHARS = 200  # truncate per-test stdout to keep JSON small


@dataclass
class TestResult:
    module: str
    test_name: str
    status: str  # "pass", "fail", "error", "xfail", "skip", "timeout"
    time_ms: float
    error: str | None = None
    output: str | None = None


def _run_one(tc: TestCase) -> TestResult:
    """Run a single test case, capturing stdout and timing."""
    if tc.rate_limit_delay > 0:
        time.sleep(tc.rate_limit_delay)

    buf = io.StringIO()
    old_stdout = sys.stdout

    start = time.monotonic()
    try:
        sys.stdout = buf
        tc.func()
        elapsed = (time.monotonic() - start) * 1000
        status = "xfail" if tc.expected_failure else "pass"
        return TestResult(
            tc.module, tc.name, status, round(elapsed, 1),
            output=buf.getvalue()[:_MAX_OUTPUT_CHARS] or None,
        )
    except AssertionError as e:
        elapsed = (time.monotonic() - start) * 1000
        if tc.expected_failure:
            return TestResult(
                tc.module, tc.name, "xfail", round(elapsed, 1),
                error=str(e)[:_MAX_OUTPUT_CHARS],
            )
        return TestResult(
            tc.module, tc.name, "fail", round(elapsed, 1),
            error=str(e)[:_MAX_OUTPUT_CHARS],
        )
    except Exception as e:
        elapsed = (time.monotonic() - start) * 1000
        return TestResult(
            tc.module, tc.name, "error", round(elapsed, 1),
            error=f"{type(e).__name__}: {e}"[:_MAX_OUTPUT_CHARS],
        )
    finally:
        sys.stdout = old_stdout


def _run_with_retry(tc: TestCase, max_retries: int = 2) -> TestResult:
    """Run a test, retrying network-tagged tests on failure."""
    for attempt in range(max_retries + 1):
        result = _run_one(tc)
        if result.status in ("pass", "xfail", "skip"):
            return result
        if "network" not in tc.tags or attempt == max_retries:
            return result
        time.sleep(3)  # backoff before retry
    return result  # type: ignore[possibly-undefined]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def run_suite(
    *,
    tags: list[str] | None = None,
    modules: list[str] | None = None,
    save_baseline: bool = False,
    compare_baseline: bool = True,
) -> str:
    """Run tests and return JSON results string.

    Default (tags=None): runs fast + network tests, excludes slow.
    To include slow: tags=["fast", "network", "slow"].

    Args:
        tags: Filter by tags. None = fast + network (default).
        modules: Filter by module name (e.g., ["papers", "search"]).
        save_baseline: Save timing results as new baseline.
        compare_baseline: Compare against saved baseline (default True).

    Returns:
        JSON string with results[], summary{}, baseline_comparison{}.
    """
    _discover()

    selected = list(_REGISTRY)
    if modules:
        selected = [t for t in selected if t.module in modules]
    if tags is not None:
        tag_set = set(tags)
        selected = [t for t in selected if tag_set & set(t.tags)]
    else:
        # Default: exclude tests that are ONLY tagged "slow"
        selected = [t for t in selected if set(t.tags) != {"slow"}]

    results = [_run_with_retry(tc) for tc in selected]

    summary = {
        "total": len(results),
        "passed": sum(1 for r in results if r.status == "pass"),
        "failed": sum(1 for r in results if r.status == "fail"),
        "errors": sum(1 for r in results if r.status == "error"),
        "xfail": sum(1 for r in results if r.status == "xfail"),
        "total_time_ms": round(sum(r.time_ms for r in results), 1),
    }

    output: dict[str, Any] = {
        "results": [asdict(r) for r in results],
        "summary": summary,
    }

    if compare_baseline:
        from ptc_tools.testing.baselines import compare_baselines
        output["baseline_comparison"] = compare_baselines(results)

    if save_baseline:
        from ptc_tools.testing.baselines import save_baselines
        path = save_baselines(results)
        output["baseline_saved_to"] = path

    return json.dumps(output, indent=2)


def run_module(module: str, **kwargs: Any) -> str:
    """Run tests for a single module."""
    return run_suite(modules=[module], **kwargs)


def list_tests() -> str:
    """List all registered tests without running them."""
    _discover()
    tests = [
        {"name": t.name, "module": t.module, "tags": t.tags, "timeout": t.timeout}
        for t in _REGISTRY
    ]
    return json.dumps(tests, indent=2)

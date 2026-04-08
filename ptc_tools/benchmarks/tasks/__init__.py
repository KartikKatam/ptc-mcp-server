"""Benchmark task definitions across all domains."""

from __future__ import annotations

from ptc_tools.benchmarks.harness import BenchmarkTask


def all_tasks() -> list[BenchmarkTask]:
    """Return all benchmark tasks across all domains."""
    from ptc_tools.benchmarks.tasks.codebase import TASKS as cb
    from ptc_tools.benchmarks.tasks.paper import TASKS as pp
    from ptc_tools.benchmarks.tasks.api import TASKS as ap
    from ptc_tools.benchmarks.tasks.impact import TASKS as im
    from ptc_tools.benchmarks.tasks.research import TASKS as wr

    return cb + pp + ap + im + wr


def tasks_by_domain(domain: str) -> list[BenchmarkTask]:
    """Return tasks for a specific domain."""
    return [t for t in all_tasks() if t.domain == domain]


def task_by_id(task_id: str) -> BenchmarkTask | None:
    """Return a specific task by ID."""
    for t in all_tasks():
        if t.task_id == task_id:
            return t
    return None

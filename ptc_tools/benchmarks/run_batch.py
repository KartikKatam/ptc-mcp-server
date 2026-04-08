"""Batch benchmark runner — orchestrates dispatch, collection, judging.

Generates dispatch info for the main Claude Code session to execute.
The main session uses Agent tool to dispatch sub-agents, collects results,
then dispatches judge agents for semantic evaluation.

Workflow:
    1. get_*_batch() → list of (task_id, agent_type, prompt) to dispatch
    2. Main session dispatches agents, collects text + usage stats
    3. build_result_from_agent() → BenchmarkResult per agent
    4. get_judge_batch() → list of (task_id, judge_prompt) for judging
    5. Main session dispatches judges, collects verdicts
    6. apply_judge_verdict() links verdicts to results
    7. aggregate_results() + save_results() for final output
"""

from __future__ import annotations

from ptc_tools.benchmarks.harness import (
    BenchmarkTask,
    build_agent_prompt,
    build_judge_prompt,
)
from ptc_tools.benchmarks.tasks import all_tasks, task_by_id

# Pilot: one representative task per domain
PILOT_TASK_IDS = ["CB-2", "PP-1", "AP-5", "IM-3", "WR-5"]
AGENT_TYPES = ["vanilla", "tools", "recipes"]


def get_pilot_batch() -> list[tuple[str, str, str]]:
    """5 tasks × 3 agents = 15 dispatches."""
    return _build_batch(PILOT_TASK_IDS)


def get_domain_batch(domain: str) -> list[tuple[str, str, str]]:
    """All tasks for one domain × 3 agents."""
    task_ids = [t.task_id for t in all_tasks() if t.domain == domain]
    return _build_batch(task_ids)


def get_full_batch() -> list[tuple[str, str, str]]:
    """25 tasks × 3 agents = 75 dispatches."""
    task_ids = [t.task_id for t in all_tasks()]
    return _build_batch(task_ids)


def get_judge_batch(
    task_outputs: dict[str, dict[str, dict]],
) -> list[tuple[str, str]]:
    """Build judge prompts for tasks that have all 3 agent outputs.

    Args:
        task_outputs: {task_id: {agent_type: output_dict}}

    Returns:
        List of (task_id, judge_prompt) tuples.
    """
    batch = []
    for task_id, agent_outputs in sorted(task_outputs.items()):
        if len(agent_outputs) < 3:
            continue  # Need all 3 agents to judge
        task = task_by_id(task_id)
        if not task:
            continue
        prompt = build_judge_prompt(task, agent_outputs)
        batch.append((task_id, prompt))
    return batch


def _build_batch(task_ids: list[str]) -> list[tuple[str, str, str]]:
    """Build (task_id, agent_type, prompt) tuples for given task IDs."""
    batch = []
    for tid in task_ids:
        task = task_by_id(tid)
        if task is None:
            continue
        for agent_type in AGENT_TYPES:
            prompt = build_agent_prompt(task, agent_type)
            batch.append((tid, agent_type, prompt))
    return batch


def batch_summary(batch: list[tuple]) -> dict:
    """Summarize a batch for display."""
    if not batch:
        return {"total": 0}
    # Handle both 3-tuple (agent) and 2-tuple (judge) batches
    domains: dict[str, int] = {}
    agents: dict[str, int] = {}
    for item in batch:
        tid = item[0]
        domain = tid.split("-")[0]
        domains[domain] = domains.get(domain, 0) + 1
        if len(item) >= 3:
            agents[item[1]] = agents.get(item[1], 0) + 1
    result: dict = {"total_dispatches": len(batch), "by_domain": domains}
    if agents:
        result["by_agent"] = agents
    return result

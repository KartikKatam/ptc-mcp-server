"""3-agent benchmark harness — dispatch, judge, aggregate.

Dispatches 3 Claude sub-agents (vanilla / tools / recipes) with the SAME
question, collects structured JSON outputs, then uses an LLM judge to
semantically evaluate correctness, completeness, precision, and actionability.

Scoring is done by a judge agent that compares all 3 outputs side-by-side,
not by keyword matching. The judge evaluates:
  - Correctness: Are the facts right? Are there hallucinations?
  - Completeness: Does the output cover all aspects of the question?
  - Precision: Is irrelevant information excluded?
  - Actionability: Could a downstream consumer use this output as-is?
  - Architecture: Does the answer demonstrate understanding of the system?

This module is designed to be called from the main Claude Code session
(not from inside PTC), since it needs to dispatch sub-agents via Task tool.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

AGENTS_DIR = Path(__file__).parent / "agents"
GROUND_TRUTH_DIR = Path(__file__).parent / "ground_truth"
RESULTS_DIR = Path(__file__).parent / "results"


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------


@dataclass
class BenchmarkTask:
    """A single benchmark task definition."""

    task_id: str
    domain: str  # "codebase", "paper", "api", "impact", "research"
    question: str
    expected_output_keys: list[str] = field(default_factory=list)
    ground_truth_file: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def ground_truth(self) -> dict | None:
        """Load ground truth from JSON file."""
        if not self.ground_truth_file:
            return None
        path = GROUND_TRUTH_DIR / self.ground_truth_file
        if not path.exists():
            return None
        return json.loads(path.read_text())


@dataclass
class BenchmarkResult:
    """Result from a single agent run on a single task."""

    task_id: str
    agent_type: str  # "vanilla", "tools", "recipes"
    output: dict[str, Any] | None = None
    raw_output: str | None = None

    # --- Usage tracking ---
    total_tokens: int = 0
    tool_uses: int = 0
    duration_ms: int = 0

    # --- Keyword scores (quick, automated) ---
    keyword_scores: dict[str, float] = field(default_factory=dict)

    # --- LLM judge scores (semantic, per-task comparison) ---
    judge_scores: dict[str, float] = field(default_factory=dict)
    judge_rank: int = 0  # 1=best, 2=middle, 3=worst for this task
    judge_notes: str = ""

    error: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class JudgeVerdict:
    """Output from the LLM judge for one task (all 3 agents)."""

    task_id: str
    rankings: dict[str, int]  # {agent_type: rank} — 1=best
    scores: dict[str, dict[str, float]]  # {agent_type: {metric: score}}
    notes: dict[str, str]  # {agent_type: qualitative assessment}
    best_agent: str
    reasoning: str  # Overall comparison reasoning
    haiku_suitable: bool  # Would Haiku be adequate for this task?
    haiku_rationale: str  # Why or why not

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------------
# Keyword scoring (fast, automated — kept as baseline)
# ---------------------------------------------------------------------------


def keyword_score(output: dict, ground_truth: dict) -> dict[str, float]:
    """Quick keyword-based scoring. Kept as a baseline alongside LLM judge.

    Returns dict with completeness, accuracy, structure scores.
    """
    scores: dict[str, float] = {}
    output_text = json.dumps(output).lower()

    facts = ground_truth.get("facts", [])
    if facts:
        matched = sum(1 for f in facts if f.lower() in output_text)
        scores["kw_completeness"] = round(matched / len(facts), 4)

    entities = ground_truth.get("entities", [])
    if entities:
        matched = sum(1 for e in entities if e.lower() in output_text)
        scores["kw_accuracy"] = round(matched / len(entities), 4)

    scores["kw_structure"] = 1.0 if isinstance(output, dict) else 0.0
    return scores


# ---------------------------------------------------------------------------
# Agent prompt loading + building
# ---------------------------------------------------------------------------


def load_agent_prompt(agent_type: str) -> str:
    """Load system prompt for an agent type."""
    path = AGENTS_DIR / f"{agent_type}.md"
    if not path.exists():
        raise FileNotFoundError(f"Agent prompt not found: {path}")
    return path.read_text()


def _resolve_question_paths(question: str, metadata: dict, agent_type: str) -> str:
    """Substitute paths in question based on agent type."""
    container_path = metadata.get("container_path", "")
    local_path = metadata.get("local_path", "")
    if not container_path or not local_path:
        return question
    if agent_type == "vanilla":
        return question.replace(container_path, local_path)
    return question


def build_agent_prompt(task: BenchmarkTask, agent_type: str) -> str:
    """Build the full prompt for dispatching an agent on a task."""
    system = load_agent_prompt(agent_type)
    question = _resolve_question_paths(task.question, task.metadata, agent_type)

    return f"""{system}

---

## Your Task

{question}

## Output Format

Respond with a single JSON object. Include these keys: {task.expected_output_keys}
Do not include markdown code fences. Output raw JSON only.
"""


# ---------------------------------------------------------------------------
# LLM Judge prompt
# ---------------------------------------------------------------------------


def build_judge_prompt(
    task: BenchmarkTask,
    results: dict[str, dict],  # {agent_type: output_dict}
) -> str:
    """Build the prompt for the LLM judge agent.

    The judge sees the original question, all 3 agent outputs, and
    ground truth hints. It produces semantic scores and rankings.
    """
    gt = task.ground_truth or {}
    gt_facts = gt.get("facts", [])
    gt_entities = gt.get("entities", [])

    # Truncate outputs to avoid overwhelming the judge
    truncated = {}
    for agent_type, output in results.items():
        text = json.dumps(output, indent=2)
        if len(text) > 15000:
            text = text[:15000] + "\n... [truncated]"
        truncated[agent_type] = text

    return f"""# Benchmark Judge

You are evaluating 3 AI agents that answered the same question with different tool access.
Your job is to compare their outputs and score each on multiple dimensions.

## Original Question

{task.question}

## Expected Output Keys

{task.expected_output_keys}

## Ground Truth Hints

These are key facts and entities a correct answer should cover (not exhaustive):
- Facts: {gt_facts}
- Key entities: {gt_entities}

## Agent Outputs

### VANILLA (WebSearch + Read only, no code execution)

```json
{truncated.get('vanilla', '{}')}
```

### TOOLS (ptc_execute with raw ptc_tools functions)

```json
{truncated.get('tools', '{}')}
```

### RECIPES (ptc_execute with 2-pass discover/extract recipes)

```json
{truncated.get('recipes', '{}')}
```

## Scoring Instructions

For each agent, score 1-10 on these dimensions:

1. **Correctness** (1-10): Are the stated facts accurate? Are there hallucinations or fabricated information? Penalize heavily for wrong information presented as fact.

2. **Completeness** (1-10): Does the output address all aspects of the question? Does it cover the key facts and entities listed above? Missing important aspects = lower score.

3. **Precision** (1-10): Is the output focused on what was asked? Is irrelevant padding excluded? Higher = more signal, less noise. An answer that is correct but includes large amounts of tangential information should score lower than one that is correct and focused.

4. **Actionability** (1-10): Could a developer/researcher use this output directly for decision-making without further research? Does the structure support programmatic consumption? Higher = more immediately useful.

5. **Depth** (1-10): Does the answer demonstrate genuine understanding of the system/topic, or is it surface-level? Does it explain mechanisms, not just list names? Does it identify non-obvious connections?

## Haiku Suitability

Also assess: would the Haiku model (fast, cheap, weaker at multi-step reasoning) produce adequate results for this specific task? Consider whether the task requires:
- Multi-step tool orchestration (Haiku struggles)
- Deep reasoning about results (Haiku struggles)
- Simple lookups or well-known facts (Haiku adequate)

## Output Format

Respond with a single JSON object:

```json
{{
  "rankings": {{"vanilla": 1, "tools": 2, "recipes": 3}},
  "scores": {{
    "vanilla": {{"correctness": 8, "completeness": 7, "precision": 6, "actionability": 7, "depth": 6}},
    "tools": {{"correctness": 9, "completeness": 8, "precision": 8, "actionability": 8, "depth": 7}},
    "recipes": {{"correctness": 9, "completeness": 9, "precision": 9, "actionability": 9, "depth": 8}}
  }},
  "notes": {{
    "vanilla": "Brief qualitative assessment of this agent's output",
    "tools": "Brief qualitative assessment",
    "recipes": "Brief qualitative assessment"
  }},
  "best_agent": "recipes",
  "reasoning": "2-3 sentence explanation of why the best agent won and where others fell short",
  "haiku_suitable": false,
  "haiku_rationale": "This task requires multi-step codebase analysis that Haiku would struggle with"
}}
```

Rankings: 1=best, 3=worst. Ties allowed (give same rank).
Output raw JSON only, no markdown fences.
"""


# ---------------------------------------------------------------------------
# JSON extraction (from agent text output)
# ---------------------------------------------------------------------------


def extract_json_from_text(text: str) -> dict | None:
    """Try to extract a JSON object from agent output text."""
    text = text.strip()

    # Try direct parse
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except (json.JSONDecodeError, TypeError):
        pass

    # Try stripping markdown code fences
    import re

    fence_match = re.search(r"```(?:json)?\s*\n(.*?)```", text, re.DOTALL)
    if fence_match:
        try:
            parsed = json.loads(fence_match.group(1))
            if isinstance(parsed, dict):
                return parsed
        except (json.JSONDecodeError, TypeError):
            pass

    # Try finding the largest { ... } block
    brace_depth = 0
    start_idx = -1
    best = None
    best_len = 0
    for i, ch in enumerate(text):
        if ch == "{":
            if brace_depth == 0:
                start_idx = i
            brace_depth += 1
        elif ch == "}":
            brace_depth -= 1
            if brace_depth == 0 and start_idx >= 0:
                candidate = text[start_idx : i + 1]
                try:
                    parsed = json.loads(candidate)
                    if isinstance(parsed, dict) and len(candidate) > best_len:
                        best = parsed
                        best_len = len(candidate)
                except (json.JSONDecodeError, TypeError):
                    pass
                start_idx = -1

    return best


def parse_judge_verdict(text: str, task_id: str) -> JudgeVerdict | None:
    """Parse judge agent output into a JudgeVerdict."""
    parsed = extract_json_from_text(text)
    if not parsed:
        return None

    try:
        return JudgeVerdict(
            task_id=task_id,
            rankings=parsed.get("rankings", {}),
            scores=parsed.get("scores", {}),
            notes=parsed.get("notes", {}),
            best_agent=parsed.get("best_agent", ""),
            reasoning=parsed.get("reasoning", ""),
            haiku_suitable=parsed.get("haiku_suitable", False),
            haiku_rationale=parsed.get("haiku_rationale", ""),
        )
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Result construction helpers
# ---------------------------------------------------------------------------


def build_result_from_agent(
    task_id: str,
    agent_type: str,
    agent_text: str,
    total_tokens: int = 0,
    tool_uses: int = 0,
    duration_ms: int = 0,
) -> BenchmarkResult:
    """Build a BenchmarkResult from an agent's text output + usage stats."""
    parsed = extract_json_from_text(agent_text)

    return BenchmarkResult(
        task_id=task_id,
        agent_type=agent_type,
        output=parsed,
        raw_output=agent_text[:8000],
        total_tokens=total_tokens,
        tool_uses=tool_uses,
        duration_ms=duration_ms,
        error="Failed to extract JSON from agent output" if parsed is None else None,
    )


def apply_keyword_scores(result: BenchmarkResult, task: BenchmarkTask) -> None:
    """Apply quick keyword-based scores to a result (mutates in place)."""
    gt = task.ground_truth
    if gt and result.output:
        result.keyword_scores = keyword_score(result.output, gt)


def apply_judge_verdict(
    results: list[BenchmarkResult],
    verdict: JudgeVerdict,
) -> None:
    """Apply judge scores/rankings to the 3 results for a task (mutates in place)."""
    for r in results:
        if r.task_id != verdict.task_id:
            continue
        agent_scores = verdict.scores.get(r.agent_type, {})
        r.judge_scores = {k: float(v) for k, v in agent_scores.items()}
        r.judge_rank = verdict.rankings.get(r.agent_type, 0)
        r.judge_notes = verdict.notes.get(r.agent_type, "")


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------


def aggregate_results(
    results: list[BenchmarkResult],
    verdicts: list[JudgeVerdict] | None = None,
) -> dict:
    """Produce comparison matrix across all tasks and agent types.

    Returns:
        {
            "by_agent": {agent_type: {metric: avg}},
            "by_domain": {domain: {agent_type: {metric: avg}}},
            "by_task": {task_id: {agent_type: {...}}},
            "win_rates": {agent_type: {"rank_1": n, "rank_2": n, "rank_3": n}},
            "usage": {agent_type: {"avg_tokens": n, "avg_duration_ms": n, "avg_tool_uses": n}},
            "haiku_suitability": {task_id: {suitable: bool, rationale: str}},
            "summary": {...},
        }
    """
    by_agent: dict[str, dict[str, list[float]]] = {}
    by_task: dict[str, dict[str, dict]] = {}
    usage: dict[str, dict[str, list]] = {}
    win_rates: dict[str, dict[str, int]] = {}
    errors = 0

    for r in results:
        if r.error:
            errors += 1

        # Judge scores by agent
        if r.agent_type not in by_agent:
            by_agent[r.agent_type] = {}
        for metric, score in r.judge_scores.items():
            by_agent[r.agent_type].setdefault(metric, []).append(score)

        # By task
        by_task.setdefault(r.task_id, {})[r.agent_type] = {
            "judge_scores": r.judge_scores,
            "judge_rank": r.judge_rank,
            "keyword_scores": r.keyword_scores,
            "total_tokens": r.total_tokens,
            "tool_uses": r.tool_uses,
            "duration_ms": r.duration_ms,
        }

        # Usage tracking
        usage.setdefault(r.agent_type, {"tokens": [], "duration_ms": [], "tool_uses": []})
        usage[r.agent_type]["tokens"].append(r.total_tokens)
        usage[r.agent_type]["duration_ms"].append(r.duration_ms)
        usage[r.agent_type]["tool_uses"].append(r.tool_uses)

        # Win rates
        if r.judge_rank > 0:
            win_rates.setdefault(r.agent_type, {"rank_1": 0, "rank_2": 0, "rank_3": 0})
            rank_key = f"rank_{r.judge_rank}"
            if rank_key in win_rates[r.agent_type]:
                win_rates[r.agent_type][rank_key] += 1

    # Average judge scores per agent
    by_agent_avg = {}
    for agent, metrics in by_agent.items():
        by_agent_avg[agent] = {
            metric: round(sum(scores) / len(scores), 2)
            for metric, scores in metrics.items()
        }

    # Average usage per agent
    usage_avg = {}
    for agent, data in usage.items():
        usage_avg[agent] = {
            "avg_tokens": round(sum(data["tokens"]) / max(len(data["tokens"]), 1)),
            "avg_duration_ms": round(sum(data["duration_ms"]) / max(len(data["duration_ms"]), 1)),
            "avg_tool_uses": round(sum(data["tool_uses"]) / max(len(data["tool_uses"]), 1), 1),
        }

    # By domain
    by_domain: dict[str, dict[str, dict[str, list[float]]]] = {}
    for r in results:
        domain = r.task_id.split("-")[0]
        by_domain.setdefault(domain, {}).setdefault(r.agent_type, {})
        for metric, score in r.judge_scores.items():
            by_domain[domain][r.agent_type].setdefault(metric, []).append(score)

    by_domain_avg: dict[str, dict[str, dict[str, float]]] = {}
    for domain, agents in by_domain.items():
        by_domain_avg[domain] = {}
        for agent, metrics in agents.items():
            by_domain_avg[domain][agent] = {
                metric: round(sum(scores) / len(scores), 2)
                for metric, scores in metrics.items()
            }

    # Haiku suitability
    haiku_suit: dict[str, dict] = {}
    if verdicts:
        for v in verdicts:
            haiku_suit[v.task_id] = {
                "suitable": v.haiku_suitable,
                "rationale": v.haiku_rationale,
            }

    task_ids = {r.task_id for r in results}

    return {
        "by_agent": by_agent_avg,
        "by_domain": by_domain_avg,
        "by_task": by_task,
        "win_rates": win_rates,
        "usage": usage_avg,
        "haiku_suitability": haiku_suit,
        "summary": {
            "total_tasks": len(task_ids),
            "total_runs": len(results),
            "errors": errors,
        },
    }


def save_results(
    results: list[BenchmarkResult],
    verdicts: list[JudgeVerdict] | None = None,
    name: str = "latest",
) -> Path:
    """Save benchmark results + judge verdicts to JSON."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    path = RESULTS_DIR / f"{name}.json"
    data = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "model": "sonnet",
        "results": [r.to_dict() for r in results],
        "verdicts": [v.to_dict() for v in (verdicts or [])],
        "aggregated": aggregate_results(results, verdicts),
    }
    path.write_text(json.dumps(data, indent=2))
    return path

"""Collect judge verdicts and produce final benchmark report.

Reads judge transcripts, extracts verdicts, combines with agent results,
and produces the final aggregated report.

Run from host filesystem:
    python3 ptc_tools/benchmarks/collect_judges.py
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

JUDGE_TRACKING = Path(__file__).parent / "results" / "_judge_tracking.json"
AGENT_RESULTS = Path(__file__).parent / "results" / "full_collected.json"
TRANSCRIPT_BASE = Path("/tmp/claude-1000/-home-kartik-personal-agentic-workflow/343fdf29-c35b-475c-8c71-a7aa47b29429/tasks")
OUTPUT_FILE = Path(__file__).parent / "results" / "final_report.json"


def extract_json(text: str) -> dict | None:
    """Extract JSON from text."""
    text = text.strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except (json.JSONDecodeError, TypeError):
        pass

    fence_match = re.search(r"```(?:json)?\s*\n(.*?)```", text, re.DOTALL)
    if fence_match:
        try:
            parsed = json.loads(fence_match.group(1))
            if isinstance(parsed, dict):
                return parsed
        except (json.JSONDecodeError, TypeError):
            pass

    depth = 0
    start = -1
    best = None
    best_len = 0
    for i, ch in enumerate(text):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start >= 0:
                candidate = text[start : i + 1]
                try:
                    parsed = json.loads(candidate)
                    if isinstance(parsed, dict) and len(candidate) > best_len:
                        best = parsed
                        best_len = len(candidate)
                except (json.JSONDecodeError, TypeError):
                    pass
                start = -1
    return best


def collect_verdicts() -> dict[str, dict]:
    """Collect all judge verdicts."""
    with open(JUDGE_TRACKING) as f:
        tracking = json.load(f)

    verdicts = {}
    for task_id, agent_id in tracking.items():
        filepath = TRANSCRIPT_BASE / f"{agent_id}.output"
        if not filepath.exists():
            verdicts[task_id] = {"error": "transcript not found"}
            continue

        last_text = None
        with open(filepath) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if msg.get("type") == "assistant":
                    for block in msg.get("message", {}).get("content", []):
                        if block.get("type") == "text":
                            last_text = block["text"]

        if last_text:
            parsed = extract_json(last_text)
            if parsed:
                verdicts[task_id] = parsed
            else:
                verdicts[task_id] = {"error": "no JSON in judge output", "raw": last_text[:500]}
        else:
            verdicts[task_id] = {"error": "no text in judge transcript"}

    return verdicts


def build_report(verdicts: dict[str, dict], agent_results: dict) -> dict:
    """Build the final benchmark report."""
    # Per-agent score accumulation
    agent_scores = defaultdict(lambda: defaultdict(list))
    agent_wins = defaultdict(lambda: {"rank_1": 0, "rank_2": 0, "rank_3": 0})
    agent_usage = defaultdict(lambda: {"tokens": [], "duration_ms": [], "tool_uses": []})

    # Per-domain accumulation
    domain_scores = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))

    # Haiku suitability
    haiku_tasks = {}

    # Per-task details
    task_details = {}

    for task_id, verdict in sorted(verdicts.items()):
        if "error" in verdict:
            task_details[task_id] = {"error": verdict["error"]}
            continue

        scores = verdict.get("scores", {})
        rankings = verdict.get("rankings", {})
        domain = task_id.split("-")[0]

        task_detail = {
            "best_agent": verdict.get("best_agent", ""),
            "reasoning": verdict.get("reasoning", ""),
            "rankings": rankings,
            "scores": scores,
            "notes": verdict.get("notes", {}),
            "haiku_suitable": verdict.get("haiku_suitable", None),
            "haiku_rationale": verdict.get("haiku_rationale", ""),
        }

        # Add usage data per agent
        for atype in ["vanilla", "tools", "recipes"]:
            key = f"{task_id}/{atype}"
            if key in agent_results:
                ar = agent_results[key]
                task_detail.setdefault("usage", {})[atype] = {
                    "tokens": ar.get("total_tokens", 0),
                    "duration_ms": ar.get("duration_ms", 0),
                    "tool_uses": ar.get("tool_uses", 0),
                }
                agent_usage[atype]["tokens"].append(ar.get("total_tokens", 0))
                agent_usage[atype]["duration_ms"].append(ar.get("duration_ms", 0))
                agent_usage[atype]["tool_uses"].append(ar.get("tool_uses", 0))

        task_details[task_id] = task_detail

        # Accumulate scores
        for atype, atype_scores in scores.items():
            if not isinstance(atype_scores, dict):
                continue
            for metric, score in atype_scores.items():
                try:
                    score_val = float(score)
                    agent_scores[atype][metric].append(score_val)
                    domain_scores[domain][atype][metric].append(score_val)
                except (ValueError, TypeError):
                    pass

        # Win rates
        for atype, rank in rankings.items():
            try:
                rank_key = f"rank_{int(rank)}"
                if rank_key in agent_wins[atype]:
                    agent_wins[atype][rank_key] += 1
            except (ValueError, TypeError):
                pass

        # Haiku
        haiku_tasks[task_id] = {
            "suitable": verdict.get("haiku_suitable"),
            "rationale": verdict.get("haiku_rationale", ""),
        }

    # Compute averages
    def avg_dict(scores_dict):
        return {
            metric: round(sum(vals) / len(vals), 2)
            for metric, vals in scores_dict.items()
            if vals
        }

    agent_averages = {atype: avg_dict(metrics) for atype, metrics in agent_scores.items()}

    domain_averages = {}
    for domain, agents in domain_scores.items():
        domain_averages[domain] = {atype: avg_dict(metrics) for atype, metrics in agents.items()}

    usage_averages = {}
    for atype, data in agent_usage.items():
        usage_averages[atype] = {
            "avg_tokens": round(sum(data["tokens"]) / max(len(data["tokens"]), 1)),
            "avg_duration_ms": round(sum(data["duration_ms"]) / max(len(data["duration_ms"]), 1)),
            "avg_tool_uses": round(sum(data["tool_uses"]) / max(len(data["tool_uses"]), 1), 1),
        }

    # Haiku summary
    haiku_suitable_count = sum(1 for v in haiku_tasks.values() if v.get("suitable"))
    haiku_total = sum(1 for v in haiku_tasks.values() if v.get("suitable") is not None)

    return {
        "summary": {
            "total_tasks": len(verdicts),
            "successful_judgments": sum(1 for v in verdicts.values() if "error" not in v),
            "failed_judgments": sum(1 for v in verdicts.values() if "error" in v),
            "model": "sonnet",
        },
        "agent_averages": agent_averages,
        "win_rates": dict(agent_wins),
        "usage": usage_averages,
        "domain_averages": domain_averages,
        "haiku_suitability": {
            "suitable_tasks": haiku_suitable_count,
            "total_assessed": haiku_total,
            "per_task": haiku_tasks,
        },
        "task_details": task_details,
    }


def main():
    print("Collecting judge verdicts...")
    verdicts = collect_verdicts()

    ok = sum(1 for v in verdicts.values() if "error" not in v)
    fail = sum(1 for v in verdicts.values() if "error" in v)
    print(f"Verdicts: {ok} ok, {fail} failed")

    for tid, v in sorted(verdicts.items()):
        if "error" in v:
            print(f"  FAILED: {tid} — {v['error'][:80]}")
        else:
            best = v.get("best_agent", "?")
            print(f"  {tid}: best={best}")

    # Load agent results
    with open(AGENT_RESULTS) as f:
        agent_data = json.load(f)

    report = build_report(verdicts, agent_data["results"])

    # Save
    with open(OUTPUT_FILE, "w") as f:
        json.dump(report, f, indent=2)

    # Print summary
    print(f"\n{'='*60}")
    print("FINAL BENCHMARK RESULTS")
    print(f"{'='*60}")

    print("\nAgent Averages (1-10 scale):")
    for atype in ["vanilla", "tools", "recipes"]:
        scores = report["agent_averages"].get(atype, {})
        if scores:
            metrics = " ".join(f"{k}={v:.1f}" for k, v in sorted(scores.items()))
            print(f"  {atype:10s}: {metrics}")

    print("\nWin Rates (rank 1 = best):")
    for atype in ["vanilla", "tools", "recipes"]:
        wins = report["win_rates"].get(atype, {})
        print(f"  {atype:10s}: 1st={wins.get('rank_1',0)} 2nd={wins.get('rank_2',0)} 3rd={wins.get('rank_3',0)}")

    print("\nUsage:")
    for atype in ["vanilla", "tools", "recipes"]:
        u = report["usage"].get(atype, {})
        print(f"  {atype:10s}: {u.get('avg_tokens',0):,d} tokens, {u.get('avg_duration_ms',0)/1000:.1f}s, {u.get('avg_tool_uses',0):.1f} tools")

    hs = report["haiku_suitability"]
    print(f"\nHaiku Suitable: {hs['suitable_tasks']}/{hs['total_assessed']} tasks")

    print(f"\nSaved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()

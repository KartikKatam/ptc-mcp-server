"""Collect results from all 75 agent transcripts.

Reads JSONL transcript files, extracts:
- Final JSON output (last assistant text block)
- Usage stats (total_tokens, tool_uses from last message's usage)
- Duration (first message timestamp to last message timestamp)

Run from host filesystem (not PTC container):
    python3 ptc_tools/benchmarks/collect_results.py
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path

TRACKING_FILE = Path(__file__).parent / "results" / "_agent_tracking.json"
TRANSCRIPT_BASE = Path("/tmp/claude-1000/-home-kartik-personal-agentic-workflow/343fdf29-c35b-475c-8c71-a7aa47b29429/tasks")
OUTPUT_FILE = Path(__file__).parent / "results" / "full_collected.json"


def extract_from_transcript(filepath: Path) -> dict:
    """Extract output, usage, and timing from an agent JSONL transcript."""
    last_text = None
    total_tokens = 0
    tool_uses = 0
    first_ts = None
    last_ts = None

    if not filepath.exists():
        return {"error": f"File not found: {filepath}"}

    with open(filepath) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue

            # Track timestamps
            ts = msg.get("timestamp")
            if ts:
                if first_ts is None:
                    first_ts = ts
                last_ts = ts

            # Extract usage from assistant messages
            if msg.get("type") == "assistant":
                usage = msg.get("message", {}).get("usage", {})
                if usage:
                    total_tokens += usage.get("input_tokens", 0) + usage.get("output_tokens", 0)

                # Count tool uses
                content = msg.get("message", {}).get("content", [])
                for block in content:
                    if block.get("type") == "tool_use":
                        tool_uses += 1
                    if block.get("type") == "text":
                        last_text = block["text"]

    # Calculate duration
    duration_ms = 0
    if first_ts and last_ts:
        try:
            t1 = datetime.fromisoformat(first_ts.replace("Z", "+00:00"))
            t2 = datetime.fromisoformat(last_ts.replace("Z", "+00:00"))
            duration_ms = int((t2 - t1).total_seconds() * 1000)
        except (ValueError, TypeError):
            pass

    # Extract JSON from last text
    output = None
    if last_text:
        output = _extract_json(last_text)

    return {
        "output": output,
        "raw_text": last_text[:8000] if last_text else None,
        "total_tokens": total_tokens,
        "tool_uses": tool_uses,
        "duration_ms": duration_ms,
        "error": None if output else "Failed to extract JSON",
    }


def _extract_json(text: str) -> dict | None:
    """Extract JSON from text (direct parse, code fence, or brace matching)."""
    import re

    text = text.strip()

    # Direct parse
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except (json.JSONDecodeError, TypeError):
        pass

    # Code fence
    fence_match = re.search(r"```(?:json)?\s*\n(.*?)```", text, re.DOTALL)
    if fence_match:
        try:
            parsed = json.loads(fence_match.group(1))
            if isinstance(parsed, dict):
                return parsed
        except (json.JSONDecodeError, TypeError):
            pass

    # Largest brace block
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


def collect_all() -> dict:
    """Collect results from all tracked agents."""
    with open(TRACKING_FILE) as f:
        tracking = json.load(f)

    results = {}
    stats = {"total": 0, "success": 0, "failed": 0, "missing": 0}

    for wave_name, agents in tracking.items():
        for task_key, agent_id in agents.items():
            stats["total"] += 1
            filepath = TRANSCRIPT_BASE / f"{agent_id}.output"

            if not filepath.exists():
                results[task_key] = {"error": "transcript not found", "agent_id": agent_id}
                stats["missing"] += 1
                continue

            extracted = extract_from_transcript(filepath)
            extracted["agent_id"] = agent_id
            results[task_key] = extracted

            if extracted.get("output"):
                stats["success"] += 1
            else:
                stats["failed"] += 1

    return {"results": results, "stats": stats}


def main():
    print("Collecting results from 75 agent transcripts...")
    data = collect_all()

    # Save
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_FILE, "w") as f:
        json.dump(data, f, indent=2, default=str)

    # Summary
    s = data["stats"]
    print(f"\nTotal: {s['total']}")
    print(f"Success: {s['success']}")
    print(f"Failed: {s['failed']}")
    print(f"Missing: {s['missing']}")

    # Per-domain summary
    domains: dict[str, dict[str, int]] = {}
    for key, result in data["results"].items():
        domain = key.split("-")[0]
        domains.setdefault(domain, {"success": 0, "failed": 0})
        if result.get("output"):
            domains[domain]["success"] += 1
        else:
            domains[domain]["failed"] += 1

    print("\nPer-domain:")
    for domain in sorted(domains):
        d = domains[domain]
        print(f"  {domain}: {d['success']} ok, {d['failed']} failed")

    # Token stats per agent type
    agent_tokens: dict[str, list[int]] = {}
    for key, result in data["results"].items():
        atype = key.split("/")[1]
        agent_tokens.setdefault(atype, []).append(result.get("total_tokens", 0))

    print("\nAvg tokens per agent type:")
    for atype in sorted(agent_tokens):
        tokens = agent_tokens[atype]
        avg = sum(tokens) / max(len(tokens), 1)
        print(f"  {atype}: {avg:.0f} avg tokens ({len(tokens)} runs)")

    print(f"\nSaved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()

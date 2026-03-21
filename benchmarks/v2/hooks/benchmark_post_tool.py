#!/usr/bin/env python3
"""PostToolUse hook — logs every tool call to JSONL for benchmark scoring.

Reads agent identity from .benchmark_state.json (written by orchestrator
before spawning each agent). Appends one JSONL entry per tool call.

Only active when .benchmark_state.json exists and has a valid agent field.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path


def read_state() -> dict:
    """Read .benchmark_state.json from project root. Returns {} if missing."""
    # Try cwd first, then look relative to this script
    for candidate in [
        Path.cwd() / ".benchmark_state.json",
        Path(__file__).resolve().parent.parent / ".benchmark_state.json",
    ]:
        if candidate.exists():
            try:
                return json.loads(candidate.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                pass
    return {}


def main() -> None:
    state = read_state()
    agent_id = state.get("agent", "")
    if not agent_id:
        # No benchmark running — exit silently
        sys.exit(0)

    task_id = state.get("task_id", "")
    log_dir = Path.cwd() / "logs"
    # Also try relative to script location
    if not log_dir.exists():
        log_dir = Path(__file__).resolve().parent.parent / "logs"
    log_path = log_dir / f"{agent_id}.jsonl"

    # Read hook input from stdin
    raw = sys.stdin.read()
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        sys.exit(0)

    tool_name = data.get("tool_name", "")
    tool_input = data.get("tool_input", {})
    tool_response = data.get("tool_response", "")
    tool_output = json.dumps(tool_response) if isinstance(tool_response, dict) else str(tool_response)

    # Compute sizes
    input_str = json.dumps(tool_input) if isinstance(tool_input, dict) else str(tool_input)
    output_str = str(tool_output)

    input_size = len(input_str)
    output_size = len(output_str)

    # Build abbreviated input summary
    summary: dict[str, str] = {}
    if isinstance(tool_input, dict):
        for k in ("file_path", "path", "pattern", "command", "query", "code", "agent_id"):
            if k in tool_input:
                v = str(tool_input[k])
                summary[k] = v[:200] if len(v) > 200 else v

    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "agent_id": agent_id,
        "task_id": str(task_id),
        "tool_name": tool_name,
        "input_size_chars": input_size,
        "output_size_chars": output_size,
        "input_tokens_est": input_size // 4,
        "output_tokens_est": output_size // 4,
        "tool_input_summary": summary,
        "session_id": data.get("session_id", ""),
        "cwd": data.get("cwd", ""),
    }

    log_dir.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a") as f:
        f.write(json.dumps(entry, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()

# PTC vs Traditional Agent Benchmark

This project benchmarks PTC (Programmatic Tool Calling) against traditional Claude Code tools on 7 codebase analysis tasks.

## Quick Start

Say **"run benchmark"** to execute the full benchmark flow.

## How It Works

1. **PostToolUse hooks** automatically log every tool call to JSONL files
2. Two agents run sequentially against the same codebase (7 tasks each)
3. A scoring script compares results against AST-generated ground truth
4. A diagnostic report reveals where PTC helps and where it doesn't

## Prerequisites

Before running, verify:
- `ground_truth/` has 7 JSON files (run `python3 scripts/generate_ground_truth.py` if missing)
- `target-codebase/` has Python source files
- PTC MCP is available (`mcp__local-ptc__ptc_execute`)

If PTC MCP is not available, add it:
```bash
claude mcp add local-ptc -- <your ptc server command>
```

---

## Benchmark Flow (what "run benchmark" does)

### Step 1: Initialize

```bash
# Clear any previous run
rm -f logs/ptc-agent.jsonl logs/traditional-agent.jsonl
rm -f ptc/task-*.json traditional/task-*.json
```

### Step 2: Run PTC Agent

Write state file:
```bash
echo '{"agent": "ptc-agent"}' > .benchmark_state.json
```

Then spawn a **general-purpose** Task agent with the PTC agent prompt below. Wait for it to finish all 7 tasks.

### Step 3: Run Traditional Agent

Update state file:
```bash
echo '{"agent": "traditional-agent"}' > .benchmark_state.json
```

Then spawn a **general-purpose** Task agent with the Traditional agent prompt below. Wait for it to finish all 7 tasks.

### Step 4: Score

```bash
rm -f .benchmark_state.json
python3 scripts/score_benchmark.py
```

### Step 5: Present Results

Read `report.md` and present the findings to the user.

---

## PTC Agent Prompt

Use this as the `prompt` when spawning the PTC agent via Task tool:

```
You are the PTC benchmark agent. Complete codebase analysis tasks using mcp__local-ptc__ptc_execute.

SETUP: Read scripts/task_prompts.json to get all task definitions.

FOR EACH TASK (1 through N):
1. Update the state file with the current task_id:
   Use Bash: echo '{"agent": "ptc-agent", "task_id": "TASK_NUMBER"}' > .benchmark_state.json
2. Read the task description from task_prompts.json
3. Use mcp__local-ptc__ptc_execute to write Python code that answers the question
   - agent_id: "benchmark-ptc"
   - role: "explorer"
   - Your code runs inside a Docker container with the project mounted at /workspace (read-only)
   - Use standard Python: open("/workspace/target-codebase/..."), os.walk, pathlib.Path, etc.
   - Available stdlib: os, ast, re, json, collections, statistics, pathlib, importlib
   - Available packages: networkx, radon, pandas, jedi, tiktoken (pre-installed)
   - Print ONLY the computed summary — not raw file contents
   - The namespace persists between calls, so you can accumulate results across calls
4. Write the final JSON answer to ptc/task-{N}.json using the Write tool
   - Match the expected_output_schema from task_prompts.json

IMPORTANT RULES:
- ALL analysis MUST go through mcp__local-ptc__ptc_execute — do NOT use Read/Grep/Glob for analysis
- The only direct tool calls should be: Read (for task_prompts.json only), Write (for result files), Bash (for state file), mcp__local-ptc__ptc_execute (for analysis)
- File paths inside PTC code use "/workspace/target-codebase/" prefix
- Do NOT use open() or file I/O outside of PTC — use the PTC tool for all codebase access

Work through all tasks in order. Write each result before moving to the next task.
```

## Traditional Agent Prompt

Use this as the `prompt` when spawning the Traditional agent via Task tool:

```
You are the Traditional benchmark agent. Complete codebase analysis tasks using standard Claude Code tools (Read, Grep, Glob).

SETUP: Read scripts/task_prompts.json to get all task definitions.

FOR EACH TASK (1 through N):
1. Update the state file with the current task_id:
   Use Bash: echo '{"agent": "traditional-agent", "task_id": "TASK_NUMBER"}' > .benchmark_state.json
2. Read the task description from task_prompts.json
3. Use Read, Grep, Glob, and Bash to analyze the target codebase
   - Files are in target-codebase/ (relative to cwd)
   - Use Glob to find files, Read to examine them, Grep to search
4. Write the final JSON answer to traditional/task-{N}.json using the Write tool
   - Match the expected_output_schema from task_prompts.json

IMPORTANT RULES:
- Do NOT use mcp__local-ptc__ptc_execute or any PTC/MCP tools
- Use ONLY Read, Grep, Glob, Bash, and Write tools
- For Bash, only use it for wc/find/other system commands — prefer Glob and Read
- Do NOT use python3 -c or python -c via Bash — this is a side-channel cheat and will be penalized
- All file paths are relative: target-codebase/producer/config.py

Work through all tasks in order. Write each result before moving to the next task.
```

---

## File Structure

```
ptc-benchmark/
├── .claude/
│   ├── CLAUDE.md              ← this file
│   └── settings.json          ← hooks config
├── .benchmark_state.json      ← written by orchestrator (agent identity for hooks)
├── target-codebase/           ← clean LPR-SingleDrone copy (157 .py files)
├── hooks/
│   ├── benchmark_post_tool.py ← PostToolUse → JSONL logging
│   └── benchmark_session.py   ← SessionStart → status check
├── scripts/
│   ├── generate_ground_truth.py
│   ├── task_prompts.json      ← 7 task definitions + expected schemas
│   ├── ptc_wrapper.py         ← standalone PTC fallback
│   └── score_benchmark.py     ← scoring + report generation
├── ground_truth/              ← 7 AST-generated answer files
├── logs/                      ← JSONL tool call logs (written by hooks)
├── ptc/                       ← PTC agent writes results here
├── traditional/               ← Traditional agent writes results here
├── report.json                ← machine-readable comparison
└── report.md                  ← human-readable comparison
```

## Scoring

Weighted composite per task:
- Context tokens consumed (25%) — from JSONL logs
- Accuracy vs ground truth (25%) — automated set comparison
- Completeness (15%) — continuous function of accuracy
- Tool call count (10%) — from JSONL logs
- Wall-clock time (10%) — from JSONL timestamps
- Structural fidelity (10%) — JSON schema match
- Synthesis depth (5%) — bonus for insights beyond raw data

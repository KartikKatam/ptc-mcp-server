# PTC Benchmark — Session Continuation Prompt

Copy everything below the line into a new Claude Code session at `/home/kartik/personal/ptc-benchmark`.

---

## Context: What This Project Is

This project benchmarks **PTC (Programmatic Tool Calling)** against traditional Claude Code tools (Read/Grep/Glob) on codebase analysis tasks. PTC runs Python code server-side via an MCP tool and returns only computed summaries, while Traditional uses native Claude Code tools that stream full file contents into context.

The target codebase is `target-codebase/` — a 157-file Python project (LPR-SingleDrone, license plate recognition).

## What Was Completed (Tracks 0-6)

All 6 benchmark tracks are done. Read `PROGRESS.md` for the full status.

**Track 0**: Fixed 4 instrumentation bugs (hook output capture, PTC path doubling, task segmentation, python3 side-channel). 10 tests passing in `scripts/test_instrumentation.py`.

**Tracks 1-6**: Expanded from 7 to 27 tasks across 6 tracks. Ran PTC agent and Traditional agent on each track cumulatively. Per-track reports in `reports/track{1-6}_*.md` and `.json`.

**Final results (Track 6, 27 tasks)**: PTC wins 19-8. 88.5% token reduction (34K vs 302K). 70 vs 181 tool calls.

## The Problem: 10 Unfixed Bugs Discovered

The benchmark revealed that **the PTC system we tested is not the PTC system we designed**. The bugs are cataloged in `PROGRESS.md` under "Bugs Found During Benchmark". Here are the critical ones:

### Bug #5 — Async helpers completely broken (CRITICAL)

**File**: `scripts/ptc_wrapper.py:146-155`

The `execute_code()` function wraps any code containing `await` in an `async def` and calls `asyncio.run()`. But when running inside the MCP server (`scripts/ptc_mcp_server.py`), FastMCP already has a running event loop. `asyncio.run()` raises `RuntimeError: asyncio.run() cannot be called from a running event loop`.

This means `await read_file()`, `await list_files()`, `await search_code()`, `await run_bash()`, and `asyncio.gather()` — the entire advertised async API — **never worked during any benchmark run**. Agents silently fell back to `open()`, `os.walk()`, `Path.read_text()` inside the `exec()` namespace.

**Fix approach**: Make `execute_code()` async and use `await` directly instead of `asyncio.run()`. Or use `loop.run_until_complete()` from the existing loop. The MCP server's `ptc_execute` tool function is sync — it needs to become async too, or bridge properly.

### Bug #11 — Silent agent adaptation (CRITICAL, behavioral)

When PTC's async helpers fail, the LLM agent just switches strategies without flagging the error. This means:
- The benchmark scores look good but measure `exec()` + `open()`, not the designed PTC API
- Hypothesis H2 ("asyncio.gather provides wall-clock advantage") was **never actually tested**
- The token reduction numbers are still valid (the pattern works) but tool call counts are misleading

### Bug #6 — No REPL pool (design gap)

`scripts/ptc_mcp_server.py` is 40 lines. It calls `ptc_wrapper.execute_code()` synchronously per request. No pool of pre-warmed REPLs, no concurrency support. Sub-agents making parallel PTC calls would serialize.

### Bug #7 — No container isolation (design gap)

`scripts/ptc_wrapper.py` uses bare `exec()` in a dict namespace. No sandboxing. PTC code has full filesystem access, can import anything, can mutate the host process.

### Bug #8 — No memory management (design gap)

`scripts/ptc_wrapper.py:105-120` — `save_namespace()` filters callables at pickle-save time but nothing monitors runtime memory. The namespace grows unbounded. No eviction, no purging of non-callable objects under pressure.

### Bug #9 — No IPC latency instrumentation (measurement gap)

`hooks/benchmark_post_tool.py` records wall-clock timestamps per tool call, but doesn't separate: MCP transport time, pickle load/save time, actual computation time. We can't tell how much of PTC's wall clock is infrastructure overhead.

### Bug #10 — Namespace pickle unbounded on disk

`scripts/ptc_wrapper.py:108` — Every call dumps the full namespace to `.ptc_namespaces/{agent_id}.pkl`. No size cap or rotation.

### Bug #12 — Traditional agent context limits (measurement gap)

At 19+ tasks, Traditional agent exhausts context and must be split into batches. The extra agent spawn overhead isn't captured in scoring, understating Traditional's true cost.

### Bug #14 — Custom packages never used (design gap)

Track 5 installed networkx/radon/libcst/jedi for tasks 20-23, but PTC agents used stdlib `ast` + `os` instead. The packages hypothesis was never tested.

## Key Files

| File | Lines | Purpose |
|------|-------|---------|
| `scripts/ptc_wrapper.py` | 200 | PTC execution engine — `execute_code()`, async helpers, namespace persistence. **Bug #5 is here (line 146-155)**. |
| `scripts/ptc_mcp_server.py` | 40 | MCP server wrapping ptc_wrapper. Only `ptc_execute` tool. **Bug #6 — no pool.** |
| `scripts/score_benchmark.py` | 905 | Scorer — JSONL parsing, per-task accuracy, composite scoring, report generation. |
| `scripts/generate_ground_truth.py` | 1867 | AST-based ground truth generator for all 27 tasks. |
| `scripts/task_prompts.json` | 808 | 27 task definitions with expected output schemas. |
| `hooks/benchmark_post_tool.py` | 93 | PostToolUse hook — logs tool calls to JSONL. **Bug #9 — no latency breakdown.** |
| `scripts/test_instrumentation.py` | 212 | 10 tests for Track 0 fixes. All passing. |
| `.claude/CLAUDE.md` | 170 | Agent prompts (PTC and Traditional), benchmark flow, file structure. |
| `PROGRESS.md` | 84 | Full progress tracker with bug catalog. |
| `reports/track{1-6}_*.md` | — | Per-track benchmark reports. |

## Architecture Decisions Made (with reasoning)

1. **Local MCP server, not Docker**: We use `scripts/ptc_mcp_server.py` (FastMCP, pickle-based) instead of the Docker-based server at `~/.claude/mcp/ptc-server/server.py`. Reasoning: simpler, no Docker dependency, sufficient for benchmarking the PTC *pattern*. But this means container isolation (bug #7) was never in scope.

2. **Dynamic task count**: Changed `NUM_TASKS = 7` to `get_num_tasks()` reading from `task_prompts.json`. Reasoning: hardcoded constant broke when we expanded beyond 7 tasks.

3. **Task segmentation via task_id in state file**: Agents write `{"agent": "ptc-agent", "task_id": "N"}` to `.benchmark_state.json` before each task. The hook reads this and stamps each log entry. Reasoning: the previous approach (inferring boundaries from Write calls to result files) failed when PTC agents used `open()` inside exec instead of the Write tool.

4. **Traditional agent split into batches for 19+ tasks**: Spawned as two sequential Task agents (1-15, then 16-27). Reasoning: single agent hit context limits. The split is not ideal for measurement but was pragmatically necessary.

5. **Scoring uses set-intersection for accuracy**: For most tasks, accuracy = |ground_truth_items ∩ result_items| / |ground_truth_items|. Reasoning: partial credit is fairer than binary pass/fail, and set comparison handles different ordering.

6. **20% composite penalty for python3 -c usage**: `detect_python_escape()` in scorer checks Bash commands for `python3 -c` / `python -c`. Reasoning: using Python via Bash is functionally identical to PTC — it's a side-channel that invalidates the comparison.

7. **PTC prompt says "use async helpers" but agents use open()**: We didn't force compliance because the async helpers are broken (bug #5). The agents adapted correctly — but this means we're benchmarking a different system than designed.

## What Needs To Happen Next

The immediate priority is fixing bug #5 (async helpers) because everything else depends on it. Once the designed API actually works, we need:

1. **Fix `execute_code()` to work inside an existing event loop** (bug #5)
2. **Add a test that async helpers work when called via MCP** (extend `test_instrumentation.py`)
3. **Re-run at least Track 1 (7 tasks) to validate the fix** and compare against current baseline
4. **Add IPC latency instrumentation** (bug #9) to separate transport/pickle/compute time
5. **Design a concurrency track** that uses sub-agents making parallel PTC calls (bugs #6, #8)
6. **Design tasks that require specific packages** and verify agents actually import them (bug #14)

The benchmark infrastructure (27 tasks, ground truth, scorer, hooks, reports) is solid. The measurement gaps are in the PTC server itself, not the benchmark harness.

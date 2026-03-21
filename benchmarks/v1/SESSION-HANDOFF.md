# PTC Benchmark -- Session Handoff

**Previous session:** 2026-03-09/10
**Session ID:** 6404fb79-e402-4462-b12b-6653b1e06650

## What Was Accomplished

### Track 8: Fix & Expand Benchmark (Complete)

Expanded the benchmark from 27 to 45 tasks across three new prompt files:
- `scripts/task_prompts_network.json` (tasks 28-36): network, HTTP, DNS, multi-agent simulation tasks
- `scripts/task_prompts.json` updated with tasks 37-45: pattern grep, docstring extraction, file enumeration, config trace, exit paths, error propagation, type flow, validation rules, test completeness

Created ground truth files for all new tasks (`ground_truth/task_28_ground_truth.json` through `task_45_ground_truth.json`), ran both PTC and Traditional agents against all 45 tasks, and generated scoring functions in `scripts/score_benchmark.py`. Final report shows **PTC wins 30-15** with 49.1% token reduction.

Key files:
- `/home/kartik/personal/ptc-benchmark/report.md` -- Final benchmark report
- `/home/kartik/personal/ptc-benchmark/report.json` -- Machine-readable results
- `/home/kartik/personal/ptc-benchmark/PROGRESS.md` -- All tracks 0-7 tracked

### PTC Skill Experiment (Complete)

Ran a 6-variant factor ablation study on tasks 37-45 to determine what skill prompt additions improve PTC interleaved chain-of-thought behavior. Variants tested: V0 (baseline), V1 (Interleave Trigger), V2 (Between-Call Reasoning), V3 (Structured Print-Back), V4 (Namespace Continuity), V5 (All combined).

**Finding:** V0 baseline already achieves 0.842 CoT accuracy and 7/9 interleaving rate naturally. No factor improved over baseline. SP (V3) was least harmful (delta -0.178). NC and IT were actively harmful. Recommendation: use SP alone if any scaffolding is needed.

Key files:
- `/home/kartik/personal/ptc-benchmark/experiment/results/comparison-report.md` -- Full comparison tables
- `/home/kartik/personal/ptc-benchmark/experiment/` -- All variant result files
- `/home/kartik/personal/agentic_workflow/skills/ptc-sandbox/SKILL.md` -- Current skill definition

### PTC MCP Hardening (Complete)

Applied 14 fixes to the PTC MCP server addressing 5 Critical, 5 High, and 4 Medium severity issues from the audit. Wrote 34 tests (28 correct on first pass, 4 fixed during audit, 1 new added). All 34 tests pass.

Key fixes applied:
- C1: Wired `execute_code_with_recovery()` into `server.py` (self-healing on REPL crash)
- C2: Docker exit code check in `_create_container()` (no more ghost containers)
- C3: Replaced `assert` with `RuntimeError` in `ipc_host.py` (descriptive errors)
- C4: Cleanup on REPL start failure (try/except with `ipc.stop()`)
- C5: Monotonic `_repl_counter` (no socket name collisions)
- H1: `max_containers` enforced from config
- H2: Sequential execution in `runtime.py` (await, not create_task)
- H4: exec_id validation with `_pending_responses` buffer
- H5: Builtins preservation in `reset_namespace`
- H6: Old connection closed on new client connect
- H7: `last_used_at` updated during `execute_code()`
- P2: Runtime error recovery (decode errors don't crash REPL)
- Pulse: Session-aware orphan container cleanup
- Label: `ptc.session_id` Docker label on container create

Key files:
- `/home/kartik/.claude/mcp/ptc-server/tests/test_hardening.py` -- 34 tests
- `/home/kartik/.claude/mcp/ptc-server/tests/AUDIT.md` -- Test audit report
- `/home/kartik/personal/ptc-benchmark/experiment/ptc-mcp-audit.md` -- Full failure mode audit (5 Critical, 7 High, 9 Medium, 10 Low, 3 Protocol, 3 Race)

---

## Open Tasks (7)

### Task 1: Fix Scoring Bugs for Tasks 35, 36, 38

**Problem:**

Three tasks have scoring bugs caused by field name mismatches between ground truth files, agent result files, and the scorer's expectations.

**Task 35 (Multi-URL Fetch):**
- Scorer at line 696 checks `res_r.get("success")` but PTC result file uses `status_code` and `keys` fields WITHOUT a `success` boolean field. PTC result has `{url, status_code, keys}` while GT has `{url, success, status_code, top_level_keys}`.
- Scorer at line 698 checks `res_r.get("top_level_keys")` but PTC result uses `keys` instead of `top_level_keys`.
- GT says `smallest_payload_url: "https://httpbin.org/user-agent"` but both PTC and TRAD results say `"https://httpbin.org/ip"` -- the ground truth may be wrong (httpbin /ip returns `{"origin": "x.x.x.x"}` which is smaller than /user-agent's response).
- PTC accuracy: 0.400 (should be higher -- it got the right data, just different field names)
- TRAD accuracy: 0.900 (TRAD result has `success` and `top_level_keys` matching GT)

**Task 36 (DNS Resolution):**
- Scorer at line 732 checks `res_r.get("ipv4_address")` for IP presence, but PTC result uses `addresses` (a list) instead of `ipv4_address` (a string).
- PTC result: `{hostname, resolved, addresses: [...], resolution_time_ms}` -- has all the data but in list form
- TRAD result: `{hostname, resolved, ipv4_address, address_family, resolution_time_ms}` -- matches scorer
- GT result: `{hostname, resolved}` only -- no IP field at all (lenient GT)
- PTC accuracy: 0.700 (loses 0.3 on the ipv4_address check it should pass)
- Also: GT has `total_resolution_time_ms: 0` which is wrong -- both agents measured real times (33ms and 43ms)

**Task 38 (Docstring Extraction):**
- Scorer at line 763 reads `ground_truth.get("functions", [])` but the GT file (`task_38_ground_truth.json`) uses `docstrings` as the key, not `functions`. This means `gt_funcs` is always empty and the scorer returns 0.
- Scorer at line 768 reads `f.get("name")` but GT entries use `function_name` as the key, not `name`.
- Both PTC and TRAD results also use `docstrings` key and `function_name` field -- matching the GT structure but not the scorer.
- Both agents scored accuracy 0.000 despite having correct data.

**How to reproduce:**
```bash
cd /home/kartik/personal/ptc-benchmark
python3 -c "
import json
gt = json.load(open('ground_truth/task_38_ground_truth.json'))
print('GT keys:', list(gt.keys()))
print('GT uses docstrings:', 'docstrings' in gt)
print('GT uses functions:', 'functions' in gt)
print('GT docstrings[0] keys:', list(gt['docstrings'][0].keys()))
"
```

**Files involved:**
- `/home/kartik/personal/ptc-benchmark/scripts/score_benchmark.py` lines 683-715 (task 35), lines 717-745 (task 36), lines 761-775 (task 38)
- `/home/kartik/personal/ptc-benchmark/ground_truth/task_35_ground_truth.json`
- `/home/kartik/personal/ptc-benchmark/ground_truth/task_36_ground_truth.json`
- `/home/kartik/personal/ptc-benchmark/ground_truth/task_38_ground_truth.json`
- `/home/kartik/personal/ptc-benchmark/ptc/task-35.json`
- `/home/kartik/personal/ptc-benchmark/ptc/task-36.json`
- `/home/kartik/personal/ptc-benchmark/ptc/task-38.json`
- `/home/kartik/personal/ptc-benchmark/traditional/task-35.json`
- `/home/kartik/personal/ptc-benchmark/traditional/task-36.json`
- `/home/kartik/personal/ptc-benchmark/traditional/task-38.json`

**What needs to be done:**

1. **Task 35 scorer (line 683-715):** Add fallback field reads:
   - Line 696: `res_r.get("success", res_r.get("status_code") == 200)` to derive success from status_code
   - Line 698: `set(res_r.get("top_level_keys", res_r.get("keys", [])))` to accept both field names
   - Verify GT `smallest_payload_url` is correct (httpbin /ip may actually be smallest)

2. **Task 36 scorer (line 717-745):** Add fallback for address list:
   - Line 732: Change `res_r.get("ipv4_address")` to `res_r.get("ipv4_address") or (res_r.get("addresses", [None])[0] if res_r.get("addresses") else None)` to accept addresses list
   - Fix GT `total_resolution_time_ms: 0` -- should be a non-zero value or removed

3. **Task 38 scorer (line 761-775):** Fix both key name bugs:
   - Line 763: `gt_funcs = ground_truth.get("functions", ground_truth.get("docstrings", []))`
   - Line 764: `res_funcs = result.get("functions", result.get("docstrings", []))`
   - Line 768: `gt_names = {f.get("name", f.get("function_name", "")) for f in gt_funcs}`
   - Line 769: `res_names = {f.get("name", f.get("function_name", "")) for f in res_funcs}`
   - Line 772-773: Same fallback pattern for the pair matching

4. **Re-run scorer** after fixes: `cd /home/kartik/personal/ptc-benchmark && python3 scripts/score_benchmark.py`

**Estimated effort:** 20 minutes

---

### Task 2: Wire Session ID to SessionStart Hook

**Problem:**

The hardened `container_manager.py` reads `~/.claude/.ptc-session-id` at container creation (line 229) to tag Docker containers with `ptc.session_id` labels. The `pulse_cleanup.py` reads the same file (line 89) to filter cleanup by session. But **nothing writes this file**. The SessionStart hook (`/home/kartik/personal/agentic_workflow/hooks/session_start.py`) does not create it. The hooks are not even registered in `~/.claude/settings.json` -- the `hooks` key is an empty object `{}`.

**How to reproduce:**
```bash
# File does not exist
ls -la ~/.claude/.ptc-session-id
# Returns: no such file or directory

# Hooks are not registered
cat ~/.claude/settings.json | python3 -c "import sys,json; print(json.dumps(json.load(sys.stdin).get('hooks',{}), indent=2))"
# Returns: {}
```

**Files involved:**
- `/home/kartik/.claude/mcp/ptc-server/container_manager.py` lines 228-231 (reads session ID file)
- `/home/kartik/.claude/mcp/ptc-server/pulse_cleanup.py` lines 87-92 (reads session ID file)
- `/home/kartik/personal/agentic_workflow/hooks/session_start.py` (should write session ID but doesn't)
- `/home/kartik/.claude/settings.json` (hooks not registered)

**What needs to be done:**

Option A (Minimal -- write file in session_start hook):
1. Add to `_handle_orchestrator_session()` in `session_start.py`:
   ```python
   session_id = os.environ.get("CLAUDE_SESSION_ID", "")
   if session_id:
       session_file = Path.home() / ".claude" / ".ptc-session-id"
       session_file.write_text(session_id)
   ```
2. Register hooks in `~/.claude/settings.json` under the `hooks` key pointing to the hooks directory scripts.

Option B (Self-contained -- write file in server.py):
1. In `server.py`, at module load or in `_ensure_cleanup_started()`, write `os.environ.get("CLAUDE_SESSION_ID", "unknown")` to `~/.claude/.ptc-session-id`. This avoids depending on hooks being registered.

**Estimated effort:** 10 minutes for Option A, 5 minutes for Option B

---

### Task 3: Complete Track 7G/7H/7I

**Problem:**

The Docker MCP validation (Track 7) completed through 7F (standalone validation tests pass), but the full benchmark runs via Docker MCP (7G: PTC 27 tasks, 7H: Traditional 27 tasks, 7I: Score and archive) were never executed. These require new Claude Code sessions since they involve running full benchmark conversations.

**How to reproduce:**
```bash
grep -A2 "7G\|7H\|7I" /home/kartik/personal/ptc-benchmark/PROGRESS.md
# Shows unchecked items: [ ] 7G, [ ] 7H, [ ] 7I
```

**Files involved:**
- `/home/kartik/personal/ptc-benchmark/PROGRESS.md` lines 56-58 (unchecked items)
- `/home/kartik/.claude/mcp/ptc-server/server.py` (Docker MCP server)
- `/home/kartik/personal/ptc-benchmark/scripts/score_benchmark.py` (scoring)
- `/home/kartik/personal/ptc-benchmark/scripts/task_prompts.json` (task definitions)

**What needs to be done:**

1. **7G:** Start a new Claude Code session as PTC agent. Run all 27 tasks (1-27) using the Docker MCP (`ptc_execute`). Ensure `.benchmark_state.json` is properly set before each task and PostToolUse hooks log to `logs/ptc-agent.jsonl`. Results go to `ptc/task-{N}.json`.

2. **7H:** Start a new Claude Code session as Traditional agent. Run all 27 tasks using only Read/Grep/Glob/Bash tools. Same logging requirements.

3. **7I:** Run `python3 scripts/score_benchmark.py` to generate `reports/track7_docker_mcp.{json,md}`. Archive previous reports.

Note: Tasks 28-45 were added after the Track 7 design. Consider running all 45 tasks instead of just 27 for a comprehensive Docker MCP comparison.

**Estimated effort:** 2-3 hours (mostly waiting for agent runs)

---

### Task 4: Fix Instrumentation Gaps for Tasks 28-45

**Problem:**

Tasks 28-45 have `context_tokens: 0` and `wall_clock: 0` in the report, meaning no JSONL instrumentation data was captured during their execution. The `tool_calls` metric comes from counting result files rather than JSONL log entries. This means the efficiency comparison for these 18 tasks relies solely on quality scores and result-file-based tool call counts, not actual measured token usage or wall clock time.

**How to reproduce:**
```bash
python3 -c "
import json
report = json.load(open('/home/kartik/personal/ptc-benchmark/report.json'))
for s in report['ptc_scores']:
    if s['task_id'] >= 28:
        print(f\"Task {s['task_id']}: tokens={s['metrics']['total_output_tokens']}, wall_clock={s['metrics']['wall_clock_seconds']}, instrumented={s['instrumented']}\")
"
# All show tokens=0, wall_clock=0, instrumented=False
```

**Files involved:**
- `/home/kartik/personal/ptc-benchmark/report.json` -- Shows zero metrics for tasks 28-45
- `/home/kartik/personal/ptc-benchmark/logs/` -- JSONL log files (likely missing entries for tasks 28-45)
- `/home/kartik/personal/agentic_workflow/hooks/post_tool_use.py` -- PostToolUse hook that writes JSONL

**What needs to be done:**

Option A (Re-run with instrumentation):
1. Configure PostToolUse hooks to write to `logs/ptc-agent.jsonl` and `logs/traditional-agent.jsonl`
2. Set `.benchmark_state.json` for each task before execution
3. Re-run tasks 28-45 for both agents
4. Re-score with `python3 scripts/score_benchmark.py`

Option B (Accept as-is, adjust scoring):
1. The scorer already handles uninstrumented tasks -- it sets `context_tokens`, `tool_calls`, and `wall_clock` relative scores to 0.5/0.5 (tie) when both are zero
2. Document in the report that tasks 28-45 are scored on quality only
3. No code changes needed, just documentation

**Estimated effort:** Option A: 2 hours; Option B: 10 minutes

---

### Task 5: Clean Up Temp Files

**Problem:**

The PTC skill experiment copied the target codebase into the agentic_workflow project directory. This 49MB directory is not needed and should be removed.

**How to reproduce:**
```bash
du -sh /home/kartik/personal/agentic_workflow/ptc-target-codebase
# 49M
ls /home/kartik/personal/agentic_workflow/ptc-target-codebase/ | head -5
```

**Files involved:**
- `/home/kartik/personal/agentic_workflow/ptc-target-codebase/` (49MB)
- Various `_task*_output.json` and `_task*_result.pkl` files inside it from the experiment

**What needs to be done:**
```bash
rm -rf /home/kartik/personal/agentic_workflow/ptc-target-codebase
```

**Estimated effort:** 1 minute

---

### Task 6: Update PROGRESS.md with Track 8

**Problem:**

The `PROGRESS.md` file documents Tracks 0-7 but has no Track 8 section for the benchmark expansion (tasks 28-45), the skill experiment, or the MCP hardening work.

**How to reproduce:**
```bash
grep -c "Track 8" /home/kartik/personal/ptc-benchmark/PROGRESS.md
# Returns: 0
```

**Files involved:**
- `/home/kartik/personal/ptc-benchmark/PROGRESS.md`

**What needs to be done:**

Append a Track 8 section after the Track 7 section:

```markdown
## Track 8: Fix & Expand Benchmark
- [x] **8A**: Add tasks 28-36 (network/HTTP/DNS/multi-agent) + ground truth + scoring
- [x] **8B**: Add tasks 37-45 (pattern/extraction/CoT) + ground truth + scoring
- [x] **8C**: Run PTC agent (45 tasks) — 143 tool calls
- [x] **8D**: Run Traditional agent (45 tasks) — 320 tool calls
- [x] **8E**: Score → PTC wins 30-15. report.{json,md}
- [ ] **8F**: Fix scoring bugs for tasks 35, 36, 38 (field name mismatches)
- [ ] **8G**: Re-score and update report

## Track 9: PTC Skill Experiment
- [x] **9A**: Define 6 variants (V0-V5) for interleaved CoT behavior
- [x] **9B**: Run all variants on tasks 37-45
- [x] **9C**: Score and generate comparison report
- [x] **9D**: Finding: V0 baseline wins; SP (V3) least harmful addition

## Track 10: PTC MCP Hardening
- [x] **10A**: Full audit of ~/.claude/mcp/ptc-server/ (5C, 7H, 9M, 10L, 3P, 3R)
- [x] **10B**: Apply 14 fixes (C1-C5, H1-H2, H4-H7, P2, Pulse, Label)
- [x] **10C**: Write 34 tests, audit 4 weak tests, add 1 missing test
- [x] **10D**: All 34 tests pass
- [ ] **10E**: Wire session ID file to SessionStart hook
```

**Estimated effort:** 5 minutes

---

### Task 7: Fix PTC Workspace Mount for Benchmark Project

**Problem:**

The PTC MCP server's `_detect_project_root()` function in `server.py` (line 39-52) detects the project root via `git rev-parse --show-toplevel`. Since the MCP server is launched from the agentic_workflow project directory, `PROJECT_ROOT` resolves to `/home/kartik/personal/agentic_workflow`, which is mounted as `/workspace` in containers.

When working on the ptc-benchmark project, agents using PTC cannot access `/workspace/ground_truth/` or `/workspace/ptc/` because those directories are in `/home/kartik/personal/ptc-benchmark/`, not under the mounted project root. This was confirmed during the handoff document creation when PTC execution failed with `FileNotFoundError: '/workspace/ground_truth/task_35_ground_truth.json'`.

**How to reproduce:**
```bash
# From a Claude Code session in agentic_workflow:
# PTC mounts /home/kartik/personal/agentic_workflow as /workspace
# ptc-benchmark files are at /home/kartik/personal/ptc-benchmark/ -- inaccessible
```

**Files involved:**
- `/home/kartik/.claude/mcp/ptc-server/server.py` lines 39-52 (`_detect_project_root()`) and line 77 (`PROJECT_ROOT`)
- `/home/kartik/.claude/mcp/ptc-server/container_manager.py` line 249 (`-v {self._project_root}:/workspace:rw`)

**What needs to be done:**

Option A (Environment variable override):
Add to `_detect_project_root()`:
```python
def _detect_project_root() -> str:
    # Allow explicit override
    override = os.environ.get("PTC_PROJECT_ROOT")
    if override:
        return override
    # ... existing git detection ...
```
Then set `PTC_PROJECT_ROOT` when working in a different project.

Option B (Mount parent directory):
Change the volume mount to mount a parent directory (e.g., `/home/kartik/personal/`) as `/workspace` so both `agentic_workflow/` and `ptc-benchmark/` are accessible. Downside: broader access scope.

Option C (Multiple volume mounts):
Add support for additional volume mounts via config or environment variable. The container could mount both the project root AND additional directories.

**Recommended:** Option A is simplest and most flexible.

**Estimated effort:** 10 minutes for Option A

---

## Quick Reference: Key File Locations

| Purpose | Path |
|---------|------|
| Benchmark project | `/home/kartik/personal/ptc-benchmark/` |
| MCP server | `/home/kartik/.claude/mcp/ptc-server/` |
| Hardening tests | `/home/kartik/.claude/mcp/ptc-server/tests/test_hardening.py` |
| Test audit | `/home/kartik/.claude/mcp/ptc-server/tests/AUDIT.md` |
| MCP audit | `/home/kartik/personal/ptc-benchmark/experiment/ptc-mcp-audit.md` |
| Skill experiment | `/home/kartik/personal/ptc-benchmark/experiment/` |
| Comparison report | `/home/kartik/personal/ptc-benchmark/experiment/results/comparison-report.md` |
| PTC sandbox skill | `/home/kartik/personal/agentic_workflow/skills/ptc-sandbox/SKILL.md` |
| Scorer | `/home/kartik/personal/ptc-benchmark/scripts/score_benchmark.py` |
| Task prompts (main) | `/home/kartik/personal/ptc-benchmark/scripts/task_prompts.json` |
| Task prompts (network) | `/home/kartik/personal/ptc-benchmark/scripts/task_prompts_network.json` |
| Ground truth dir | `/home/kartik/personal/ptc-benchmark/ground_truth/` |
| PTC results dir | `/home/kartik/personal/ptc-benchmark/ptc/` |
| Traditional results dir | `/home/kartik/personal/ptc-benchmark/traditional/` |
| Pulse cleanup | `/home/kartik/.claude/mcp/ptc-server/pulse_cleanup.py` |
| Container manager | `/home/kartik/.claude/mcp/ptc-server/container_manager.py` |
| IPC host | `/home/kartik/.claude/mcp/ptc-server/ipc_host.py` |
| Runtime | `/home/kartik/.claude/mcp/ptc-server/sandbox_runtime/runtime.py` |
| Config | `/home/kartik/.claude/mcp/ptc-server/config.json` |
| Server entry point | `/home/kartik/.claude/mcp/ptc-server/server.py` |
| SessionStart hook | `/home/kartik/personal/agentic_workflow/hooks/session_start.py` |
| Settings | `/home/kartik/.claude/settings.json` |
| Temp files to delete | `/home/kartik/personal/agentic_workflow/ptc-target-codebase/` |
| Progress tracker | `/home/kartik/personal/ptc-benchmark/PROGRESS.md` |

## Recommended Task Order

1. **Task 5: Clean up temp files** -- 1 minute, frees 49MB, zero risk
2. **Task 1: Fix scoring bugs** -- 20 minutes, high impact (3 tasks scored incorrectly)
3. **Task 6: Update PROGRESS.md** -- 5 minutes, documentation hygiene
4. **Task 2: Wire session ID** -- 10 minutes, enables pulse cleanup to work
5. **Task 7: Fix workspace mount** -- 10 minutes, unblocks PTC use from benchmark project
6. **Task 4: Fix instrumentation** -- 10 minutes (Option B) or 2 hours (Option A)
7. **Task 3: Complete Track 7G/7H/7I** -- 2-3 hours, requires full benchmark re-runs

# PTC Benchmark: Fix & Expand — Progress Tracker

## Track 0: Fix MCP & Instrumentation

- [x] **0A**: Fix PostToolUse hook — `tool_output` → `tool_response`
- [x] **0B**: Fix PTC helper paths — WORKSPACE to project root
- [x] **0C**: Simplify MCP — remove ptc_status/reset/shutdown
- [x] **0D**: Fix task segmentation — task_id already in hook, prompts updated
- [x] **0E**: Guard against python3-via-Bash — detect_python_escape + 20% penalty in scorer
- [x] **0F**: Write instrumentation tests — 10 tests in scripts/test_instrumentation.py
- [x] **0G**: Update CLAUDE.md agent prompts — task_id protocol, no python3 -c, no /workspace
- [x] **0H**: Run instrumentation tests — 10/10 passed

## Track 1: Re-baseline
- [x] **1A**: Run PTC agent (7 tasks) — 38 tool calls, 33K tokens
- [x] **1B**: Run Traditional agent (7 tasks) — 120 tool calls, 93K tokens
- [x] **1C**: Score → PTC wins 4-3, 64.4% token reduction. reports/track1_baseline.md

## Track 2: PTC Efficiency (tasks 8-11)
- [x] **2A**: Add tasks 8-11 + ground truth — 4 new tasks + scoring functions
- [x] **2B**: Run PTC agent (1-11) — 69 tool calls
- [x] **2C**: Run Traditional agent (1-11) — 97 tool calls
- [x] **2D**: Score → PTC wins 6-5. reports/track2_efficiency.md

## Track 3: Token Economics (tasks 12-15)
- [x] **3A**: Add tasks 12-15 + ground truth + scoring functions
- [x] **3B**: Run PTC agent (1-15) — 77 tool calls
- [x] **3C**: Run Traditional agent (1-15) — 112 tool calls
- [x] **3D**: Score → PTC wins 9-6. reports/track3_token_economics.md

## Track 4: Task Type Expansion (tasks 16-19)
- [x] **4A**: Add tasks 16-19 + ground truth + scoring functions
- [x] **4B**: Run PTC agent (1-19) — 86 tool calls
- [x] **4C**: Run Traditional agent (1-19) — 160 tool calls (hit context limit, task 19 completed separately)
- [x] **4D**: Score → PTC wins 16-3. reports/track4_task_types.md

## Track 5: Custom Packages (tasks 20-23)
- [x] **5A**: Add tasks 20-23 + ground truth + scoring + installed networkx/radon/libcst/jedi
- [x] **5B**: Run PTC agent (1-23) — 65 tool calls
- [x] **5C**: Run Traditional agent (1-23) — 179 tool calls (split into 1-15 + 16-23)
- [x] **5D**: Score → PTC wins 20-3. reports/track5_packages.md

## Track 6: Failure Modes & Limits (tasks 24-27)
- [x] **6A**: Add tasks 24-27 + ground truth + scoring functions
- [x] **6B**: Run PTC agent (1-27) — 70 tool calls
- [x] **6C**: Run Traditional agent (1-27) — 181 tool calls (split 1-15 + 16-27)
- [x] **6D**: Score → PTC wins 19-8. reports/track6_limits.md

## Track 7: Docker MCP Validation
- [x] **7A**: Kill stale containers, clean IPC sockets, clear old artifacts
- [x] **7B**: Init git repo for project root detection
- [x] **7C**: Fix Docker MCP return format — return plain stdout instead of JSON envelope
- [x] **7D**: Register Docker MCP as `local-ptc` (same name, seamless swap)
- [x] **7E**: Update PTC agent prompt — `/workspace/target-codebase/`, direct Python I/O, list packages
- [x] **7F**: Standalone validation (7 tests) — all pass on local MCP
- [ ] **7G**: Run PTC agent (27 tasks) via Docker MCP — *requires new session*
- [ ] **7H**: Run Traditional agent (27 tasks) — *requires new session*
- [ ] **7I**: Score & archive as `reports/track7_docker_mcp.{json,md}`

---

## Bugs Found During Benchmark

### Pre-existing (Fixed in Track 0)

| # | Bug | File | Root Cause | Status |
|---|-----|------|------------|--------|
| 1 | `output_tokens_est` always 0 | `hooks/benchmark_post_tool.py:55` | Hook reads `tool_output` but Claude Code sends `tool_response` | **Fixed** |
| 2 | PTC helpers fail silently (double path) | `scripts/ptc_wrapper.py:30` | `WORKSPACE` points to `project_root/target-codebase/`, agent passes `target-codebase/...` paths → `target-codebase/target-codebase/...` | **Fixed** |
| 3 | PTC tasks 4-7 show 0 calls | `scripts/score_benchmark.py:78` | Agent wrote results via `open()` inside PTC instead of Write tool → scorer's Write-boundary segmentation missed them | **Fixed** (task_id protocol) |
| 4 | Traditional agent cheats via python3 | No guard existed | Task 7 used `python3 -c "..."` via Bash — same compute as PTC through a side channel | **Fixed** (detection + 20% penalty) |

### Local MCP Bugs — Discovered During Benchmark Runs (Tracks 1-6)

| # | Bug | File | Root Cause | Docker MCP Status |
|---|-----|------|------------|-------------------|
| 5 | **Async helpers completely broken** | `scripts/ptc_wrapper.py:153` | `asyncio.run()` inside MCP's event loop → `RuntimeError`. Every `await read_file()` fails silently. | **Fixed** — Docker executor uses direct `await` in REPL |
| 6 | **No REPL pool** | `scripts/ptc_mcp_server.py` | Single-threaded `exec()` per call, no pool. | **Fixed** — ContainerManager supports 6 REPLs/container |
| 7 | **No container isolation** | `scripts/ptc_wrapper.py` | Bare `exec()` in host process, no sandboxing. | **Fixed** — Docker with memory/CPU limits |
| 8 | **No memory pressure management** | `scripts/ptc_wrapper.py:105-120` | Namespace grows unbounded, no eviction. | **Partial** — `_evict_if_over_limit` exists (`executor.py:121`) but never called |
| 9 | **No IPC latency instrumentation** | `hooks/benchmark_post_tool.py` | Can't separate MCP transport from computation time. | **Still missing** — hooks don't separate transport/compute |
| 10 | **Namespace pickle unbounded** | `scripts/ptc_wrapper.py:108` | Pickle dumps grow large with no cap. | **Fixed** — Docker uses in-memory namespace, no pickle |
| 11 | **Agent silently adapts around broken API** | N/A (behavioral) | Agents switch to `open()` when `await read_file()` fails. | **Eliminated** — prompt now explicitly uses direct Python |
| 12 | **Traditional agent hits context limits** | N/A (architectural) | 19+ tasks exhaust context, needs batch splits. | **Unchanged** — Traditional agent unmodified |
| 13 | **`NUM_TASKS` was hardcoded to 7** | `scripts/score_benchmark.py:26` | Scorer only scored 7 tasks. | **Fixed** (dynamic `get_num_tasks()`) |
| 14 | **Installed packages never used** | Track 5 design | Agents used stdlib instead of networkx/radon/etc. | **Testable now** — packages installed in Docker container, prompt lists them |

### Docker MCP Infrastructure Bugs

Found during Docker MCP codebase exploration (`~/.claude/mcp/ptc-server/`):

| # | Bug | File:Line | Description | Severity |
|---|-----|-----------|-------------|----------|
| D1 | `mcp_proxy` strategy stub | `tool_dispatcher.py:174` | Strategy handler returns hardcoded `{"error": "mcp_proxy not implemented"}`. Any tool routed via `mcp_proxy` always fails. | Low — no tools currently use this strategy |
| D2 | Cancel received but no-op | `sandbox_runtime/runtime.py:93` | `cancel` message is logged but doesn't actually cancel the running execution. Long-running code can't be interrupted. | Medium — timeout is the only safeguard |
| D3 | `_evict_if_over_limit()` never called | `sandbox_runtime/executor.py:121` | Eviction method defined but no code path invokes it. Namespace grows until container OOM. | Medium — containers have Docker memory limits as fallback |
| D4 | `register_parent()` not exposed via MCP | `container_manager.py:194` | Sub-agent → parent routing exists in ContainerManager but no MCP tool exposes it. Sub-agents can't share parent containers. | Low — no sub-agent use case yet |
| D5 | `max_tool_calls_per_execution` not enforced | `config.json:43` | Config value (50) exists but `IpcHost` constructor doesn't receive it. No per-execution tool call limit. | Medium — runaway tool loops possible |
| D6 | `cleanup_idle_containers()` never scheduled | `container_manager.py:505` | Method exists for cleaning idle containers but no background task or cron invokes it. Idle containers accumulate. | Low — manual `ptc_shutdown_all` works |
| D7 | `network_mode: "none"` in config but ignored | `config.json:53` | Config specifies `network_mode: "none"` but `_create_container()` uses `_isolate_network()` (disconnect after creation) instead of passing `--network=none` to `docker run`. Brief network window during container startup. | Low — `_isolate_network` achieves same result post-creation |
| D8 | `subprocess_dispatch` blocks event loop | `tool_dispatcher.py:66-78` | Uses `loop.run_in_executor()` but the ptc_tools function itself may call subprocess synchronously, blocking the thread pool. | Low — only affects tool stubs, not direct Python I/O |
| D9 | pip install failure silent | `container_manager.py:413-423` | On pip failure, logs error and returns without raising. Container continues without packages. Agent has no indication packages are missing. | Medium — agent code using missing packages fails with confusing ImportError |
| D10 | Socket cleanup race condition | `ipc_host.py:271-276` | `stop()` calls `os.unlink(socket_path)` after `server.wait_closed()`, but another REPL could start connecting to the same path between close and unlink. | Low — unlikely with sequential REPL creation |

### Bugs Discovered During Docker Benchmark Run

*To be populated during Track 7G/7H execution.*

### Summary

- **5 bugs fixed** in Track 0 (instrumentation & paths, including #13)
- **2 critical local MCP bugs** (#5 async broken, #11 silent fallback) — both resolved by Docker MCP
- **3 local MCP design gaps resolved** by Docker (#6 REPL pool, #7 container isolation, #10 pickle)
- **1 partially resolved** (#8 memory eviction exists but uncalled)
- **2 measurement gaps remain** (#9 IPC latency, #12 Traditional context splits)
- **10 Docker MCP infrastructure bugs** cataloged (0 critical, 4 medium, 6 low)
- **1 design gap now testable** (#14 custom packages)

## Track 8: Fix & Expand Benchmark
- [x] **8A**: Add tasks 28-36 (network/HTTP/DNS/multi-agent) + ground truth + scoring
- [x] **8B**: Add tasks 37-45 (pattern/extraction/CoT) + ground truth + scoring
- [x] **8C**: Run PTC agent (45 tasks) — 143 tool calls
- [x] **8D**: Run Traditional agent (45 tasks) — 320 tool calls
- [x] **8E**: Score → PTC wins 30-15. report.{json,md}
- [x] **8F**: Fix scoring bugs for tasks 35, 36, 38 (field name mismatches)
- [x] **8G**: Re-score → PTC wins 32-13. report.{json,md} updated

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

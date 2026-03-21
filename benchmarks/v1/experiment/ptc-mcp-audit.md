# PTC MCP Server Audit -- Failure Modes & Edge Cases

**Audit Date:** 2026-03-09
**Auditor:** Claude Opus 4.6 (automated code audit)
**Scope:** All files in `~/.claude/mcp/ptc-server/` (18 Python files, 1 JSON config, 7 Dockerfiles, 2 shell scripts)

---

## Architecture Overview

The PTC MCP server provides persistent Python execution sandboxes inside Docker containers, exposed as MCP tools (`ptc_execute`, `ptc_status`, `ptc_reset_namespace`, `ptc_shutdown`, `ptc_shutdown_all`).

**Component stack (host side):**
```
server.py          -- FastMCP entry point, tool registration, TTL cleanup loop
  |
container_manager.py -- Container lifecycle, REPL pool routing, per-agent locks
  |
ipc_host.py        -- Unix socket server (one per REPL), send_execute/health_check
  |
ipc_protocol.py    -- NDJSON message encoding/decoding (ExecuteMsg, PingMsg, etc.)
  |
event_logger.py    -- Append-only JSONL observability log
```

**Component stack (container side):**
```
sandbox_runtime/runtime.py   -- Entry point, connects to host Unix socket, dispatch loop
  |
sandbox_runtime/executor.py  -- exec() with persistent namespace, memory eviction
```

**Data flow:**
1. Agent calls `ptc_execute(agent_id, role, code)`
2. `ContainerManager.get_or_create_repl()` routes agent to container + REPL
3. `ContainerManager.execute_code()` acquires per-agent lock, calls `IpcHost.send_execute()`
4. `IpcHost` encodes an NDJSON `ExecuteMsg`, sends over Unix socket, waits for response
5. Container-side `runtime.py` reads the message, dispatches to `Executor.execute()`
6. `Executor` runs `exec(code, namespace)`, captures stdout/stderr, sends `CompleteMsg`/`ErrorMsg` back
7. Result propagates back up through IPC -> ContainerManager -> server.py -> agent

**Auxiliary systems:**
- `kernel_manager.py` -- An older/alternative container manager (not wired into server.py). Uses `docker exec -i` stdin piping instead of Unix socket IPC. Has its own health check, retry, and state file management. Appears to be dead code or a previous generation.
- `tool_implementations/` -- 13 standalone tool modules with `fallback()` functions. Not registered in `server.py`. Appear to be vestigial from a previous 15-tool architecture.

---

## Critical Failures (Agent-Halting)

### C1: `get_or_create_repl()` does not detect dead connections (stale REPL handles)

- **File:Line**: `container_manager.py:70-76`
- **Trigger**: Container crashes, OOMs, or REPL process dies inside container. The next `ptc_execute` call hits the cached `ReplHandle` whose IPC connection is dead.
- **Symptom**: `send_execute()` will either: (a) hang until timeout waiting for a response that never comes from a dead socket, or (b) raise `BrokenPipeError`/`ConnectionResetError` on write. Agent gets `ERROR: AssertionError: No connection -- call start() first` or `ERROR: BrokenPipeError` or waits for the full timeout.
- **Impact**: **CRITICAL.** Every subsequent `ptc_execute` for that agent_id will fail or timeout indefinitely until the server process restarts. There is no self-healing path. The `execute_code_with_recovery()` method exists (lines 113-137) but **is never called** -- `server.py:125` calls `execute_code()` directly.
- **Current handling**: `execute_code()` (line 99) does no health check. `execute_code_with_recovery()` exists but is dead code.
- **Suggested fix**: Wire `execute_code_with_recovery()` into `server.py` instead of `execute_code()`, or add health-check-on-failure to `execute_code()` with automatic REPL restart.

### C2: `_create_container()` does not check `docker run` exit code

- **File:Line**: `container_manager.py:235-240`
- **Trigger**: Docker image not found (`ptc-{role}:latest` not built), Docker daemon down, disk full, resource exhaustion.
- **Symptom**: `docker run` fails silently. `proc.communicate()` returns non-zero but the return code is never checked. A `ContainerInfo` is created and stored in `self._containers` (line 249) even though no container actually exists. All subsequent REPL creation and code execution for this container will fail with confusing Docker errors.
- **Impact**: **CRITICAL.** The agent gets a cascade of failures: REPL start fails, but the container entry stays in the tracking dict, so `get_or_create_repl()` may route more agents to a ghost container.
- **Current handling**: None. The `proc.communicate()` output (including stderr with the actual Docker error) is discarded.
- **Suggested fix**: Check `proc.returncode != 0` after `communicate()`. If non-zero, raise `RuntimeError` with the stderr content. Do NOT add the container to `self._containers`.

### C3: `send_execute()` uses `assert` for connection validation

- **File:Line**: `ipc_host.py:73-74`
- **Trigger**: Calling `send_execute()` when the container-side REPL hasn't connected yet, or after the connection has been lost and `_writer`/`_reader` reset to `None`.
- **Symptom**: `AssertionError: No connection -- call start() first`. Since `assert` is used, this can be silenced entirely if Python is run with `-O` (optimized mode), which would then cause `AttributeError: 'NoneType' object has no attribute 'write'`.
- **Impact**: **CRITICAL.** The error message is misleading ("call start() first" when the real problem is the REPL hasn't connected). With `-O` flag, the error becomes a confusing `NoneType` error.
- **Current handling**: Bare `assert` statements.
- **Suggested fix**: Replace `assert` with explicit `if self._writer is None: raise RuntimeError(...)` using a descriptive message like "REPL not connected (container may have crashed)".

### C4: Container creation succeeds but REPL start fails leaves orphaned container

- **File:Line**: `container_manager.py:366-432` (`_start_repl_in_container`)
- **Trigger**: `_wait_for_repl_ready()` raises `RuntimeError("REPL not ready within Xs")` -- e.g., the Python runtime inside the container crashes on import, or the socket connection is rejected.
- **Symptom**: The container is created and tracked in `self._containers`, the IPC host is started and listening, but the REPL never connects. The `RuntimeError` propagates up to `server.py:126` which catches it and returns `ERROR: RuntimeError: REPL not ready within 5s`. The container remains in `self._containers` indefinitely, consuming Docker resources. The IPC host socket remains open but unused.
- **Impact**: **CRITICAL.** Each retry creates another orphaned container. Over time, Docker resource exhaustion.
- **Current handling**: The exception propagates but cleanup doesn't happen. The IPC host `start()` was called (line 387) but `stop()` is never called in the error path.
- **Suggested fix**: Wrap `_start_repl_in_container` in a try/except that calls `ipc.stop()` and (if no other REPLs use the container) `stop_container()` on failure.

### C5: `repl_index` collision after REPL stop and restart

- **File:Line**: `container_manager.py:376`
- **Trigger**: Agent A gets REPL at index 0, Agent A stops, Agent B gets assigned to the same container. `repl_index = len(container.repls)` is 0 again, so the socket name is `repl-0.sock` -- the same socket file that Agent A's dead REPL was using.
- **Symptom**: If the old REPL process is still alive (zombied, slow to die), the new REPL process may fail to connect to the socket because the old one still holds it, or may connect and receive stale messages. The `ipc_host.py:46-47` does `os.unlink(socket_path)` before starting, but this creates a TOCTOU race with the container-side process.
- **Impact**: **CRITICAL.** Wrong REPL gets messages, or connection fails entirely.
- **Current handling**: `IpcHost.start()` unlinks the socket file, but there is a race window. `stop_repl()` uses `pkill -f repl-{index}.sock` which may not kill the process fast enough.
- **Suggested fix**: Use a monotonically increasing counter instead of `len(container.repls)` for repl_index, or use a UUID-based socket name.

---

## High Severity (Degraded Performance)

### H1: No `max_containers` enforcement in `ContainerManager`

- **File:Line**: `container_manager.py:92` (`_create_container` called from `get_or_create_repl`)
- **Trigger**: Many agents with different roles, or agents that don't share containers. Each new role creates a new container.
- **Symptom**: Unlimited container creation. The config has `"max_containers": 8` but `ContainerManager` never reads or enforces it. `KernelManager` (line 85-93) enforces `max_kernels` but is dead code.
- **Impact**: **HIGH.** Docker host resource exhaustion (memory, CPU, PIDs).
- **Current handling**: None.
- **Suggested fix**: Check `len(self._containers) >= config["resource_limits"]["max_containers"]` before `_create_container()`.

### H2: `_handle_execute` in runtime.py uses `asyncio.create_task()` -- no concurrency guard

- **File:Line**: `sandbox_runtime/runtime.py:74`
- **Trigger**: Host sends multiple `ExecuteMsg` in rapid succession (possible if agent lock is released or multiple agents share a REPL).
- **Symptom**: Multiple `exec()` calls run concurrently in the same namespace. One code block can observe partially-mutated state from another. Interleaved `sys.stdout`/`sys.stderr` capture -- one execution captures another's output. Responses may arrive out of order.
- **Impact**: **HIGH.** Silent data corruption in namespace. Wrong output returned for wrong exec_id.
- **Current handling**: The host side has per-agent locks (`container_manager.py:104`), but: (a) different agents sharing a container have different locks, and (b) the container-side has NO concurrency control.
- **Suggested fix**: Use a semaphore or sequential queue in `runtime.py` instead of `create_task()`, or use `await _handle_execute(...)` directly.

### H3: `health_check()` and `send_execute()` share the same reader -- interleaved responses

- **File:Line**: `ipc_host.py:66-124`
- **Trigger**: `health_check()` is called while a `send_execute()` response is pending (e.g., during `execute_code_with_recovery()`). The health_check reads a line from `self._reader` that was actually the execute response, not the pong.
- **Symptom**: `health_check()` returns `False` (because it got a `CompleteMsg` instead of `PongMsg`). The execute response is consumed and lost. The `send_execute()` caller then times out waiting for a response that was already eaten.
- **Impact**: **HIGH.** Lost execution results, false health-check failures, cascading timeout errors.
- **Current handling**: None. Single reader, no message routing by type.
- **Suggested fix**: Either: (a) never call health_check while an execute is pending (protocol-level guarantee), or (b) implement message routing that dispatches by `type` field, queuing responses for the appropriate waiter.

### H4: Timeout during `send_execute()` leaves REPL in unknown state

- **File:Line**: `ipc_host.py:83-90`
- **Trigger**: Code execution exceeds timeout. `asyncio.TimeoutError` is caught and `{"type": "error", "message": "Timeout"}` is returned.
- **Symptom**: The REPL process is still running the code. When it eventually completes, it writes a response to the socket. This response becomes a "ghost message" that the next `send_execute()` will read instead of its own response, causing mismatched exec_id results.
- **Impact**: **HIGH.** After any timeout, ALL subsequent executions on that REPL will return wrong results (shifted by one).
- **Current handling**: Timeout is caught but the REPL is not killed or reset. The stale response remains in the socket buffer.
- **Suggested fix**: After timeout, either (a) kill and restart the REPL, or (b) drain the socket buffer before the next send, or (c) validate `exec_id` in responses and discard mismatches.

### H5: `reset_namespace()` clears `globals()` including `__builtins__`

- **File:Line**: `container_manager.py:177-183`
- **Trigger**: Agent calls `ptc_reset_namespace`.
- **Symptom**: The code `globals().clear()` is executed inside the REPL. This removes `__builtins__`, meaning ALL subsequent code execution will fail with `NameError: name 'print' is not defined` (or any builtin). The REPL is permanently broken.
- **Impact**: **HIGH.** Agent loses the REPL entirely and must create a new one (but `get_or_create_repl` returns the existing broken one).
- **Current handling**: None. No validation of what `globals().clear()` does.
- **Suggested fix**: Use `{k: v for k, v in globals().items() if k.startswith('_')}` or rebuild the namespace dict preserving `__builtins__`. Or reset the namespace via the `Executor` class's `_namespace` dict directly, preserving the `__builtins__` key.

### H6: `_handle_client` replaces connection without closing the old one

- **File:Line**: `ipc_host.py:56-64`
- **Trigger**: A second REPL process connects to the same socket (e.g., after a restart attempt, or pkill was too slow and both old and new processes connect).
- **Symptom**: `self._reader` and `self._writer` are silently replaced with the new connection. The old connection's writer is never closed, leaking a file descriptor and potentially leaving the old REPL process hanging. Messages in flight on the old connection are lost.
- **Impact**: **HIGH.** Connection leak, lost messages, potential dual-writer corruption.
- **Current handling**: None. The old writer/reader are simply overwritten.
- **Suggested fix**: Close the old writer before accepting the new one, or reject the new connection.

### H7: `last_used_at` never updated during code execution

- **File:Line**: `container_manager.py:99-111` (`execute_code`)
- **Trigger**: Agent actively uses a container for code execution but never calls `get_or_create_repl()` again.
- **Symptom**: `container.last_used_at` is only set during `_start_repl_in_container` (line 419). During active use via `execute_code()`, it is never updated. The TTL cleanup loop (`cleanup_idle_containers`, line 318-334) checks `last_used_at` and may destroy a container that has active REPLs if it was created long enough ago. The check `len(container.repls) == 0` at line 323 prevents this for containers with active REPLs, but if the REPL is stopped just before the check, the container could be cleaned up while the agent still expects to use it.
- **Impact**: **MEDIUM-HIGH.** Mostly prevented by the `repls == 0` guard, but creates a narrow race window.
- **Current handling**: Partial -- the `repls == 0` guard prevents most cases.
- **Suggested fix**: Update `container.last_used_at` inside `execute_code()`.

---

## Medium Severity (Edge Cases)

### M1: `_start_repl_in_container` called from `docker exec -d` -- no exit code check

- **File:Line**: `container_manager.py:390-402`
- **Trigger**: `docker exec -d` is used to start the REPL process. `-d` (detached) means the command returns immediately regardless of whether the process actually started successfully.
- **Symptom**: `proc.wait()` completes with exit code 0 (because Docker successfully dispatched the command), but the REPL process may crash immediately on startup (e.g., `ImportError` for `ipc_protocol` or `sandbox_runtime.executor`). The code then calls `_wait_for_repl_ready()` which will timeout after 5s.
- **Impact**: **MEDIUM.** The timeout catch in `_wait_for_repl_ready` handles this case, but the error message is unhelpful -- "REPL not ready within 5s" doesn't tell the agent WHY the REPL crashed.
- **Current handling**: `_wait_for_repl_ready` timeout, but no diagnostic info from the failed REPL process.
- **Suggested fix**: After `_wait_for_repl_ready` fails, run `docker logs` or `docker exec ... cat /tmp/repl-error.log` to capture the REPL's crash output and include it in the error message.

### M2: Event logger file I/O is synchronous and unbounded

- **File:Line**: `event_logger.py:45-46`
- **Trigger**: Every `ptc_execute` generates at least 2 log entries (exec_start + exec_complete/error). High-throughput usage causes repeated synchronous file opens/writes.
- **Symptom**: (a) Latency spike on every execution due to synchronous `open()`/`write()` in an async context. (b) Log file grows unbounded -- no rotation, no size cap. Over weeks of usage, can consume significant disk space. (c) On NFS or slow filesystems, this can cause multi-second delays.
- **Impact**: **MEDIUM.** Performance degradation, potential disk exhaustion.
- **Current handling**: None. No log rotation, no async I/O.
- **Suggested fix**: Use async file I/O (aiofiles), add log rotation or max file size, or buffer writes.

### M3: `_evict_if_over_limit()` uses inaccurate size estimation

- **File:Line**: `sandbox_runtime/executor.py:109-149`
- **Trigger**: Namespace contains objects with deep references (e.g., pandas DataFrames, nested dicts, numpy arrays). `sys.getsizeof()` only measures the shallow size of the object, not the total memory footprint.
- **Symptom**: Namespace appears to be under 512MB by `sys.getsizeof()` accounting but actually consumes 2GB+ of actual memory. Container hits OOM and is killed, losing all namespace state.
- **Impact**: **MEDIUM.** False sense of memory safety. OOM kills are not handled gracefully.
- **Current handling**: `sys.getsizeof()` only. `TypeError` is caught and those objects are skipped entirely (size counted as 0).
- **Suggested fix**: Use `pympler.asizeof.asizeof()` for deep size measurement, or track allocations via `tracemalloc`.

### M4: `_execute_async()` wraps code with naive indentation

- **File:Line**: `sandbox_runtime/executor.py:72-83`
- **Trigger**: Code containing multi-line strings with significant whitespace, or code that uses `textwrap.dedent()` internally, or code that has comments at column 0.
- **Symptom**: `textwrap.indent(code, "    ")` blindly adds 4 spaces to every line. This breaks: (a) triple-quoted strings that depend on exact indentation, (b) code that mixes tabs and spaces. The `locals()` capture at the end may also miss variables set via `exec()` or dynamic assignment.
- **Impact**: **MEDIUM.** Async code may produce wrong output or fail with `IndentationError` in edge cases.
- **Current handling**: No validation of the wrapping result.
- **Suggested fix**: Use `ast.parse()` on the wrapped code to validate it before execution, or use a more sophisticated code transformer.

### M5: `_cap_output()` truncates by byte count on a string

- **File:Line**: `server.py:67-73`
- **Trigger**: Output contains multi-byte UTF-8 characters (e.g., CJK characters, emojis). `len(output)` counts characters, not bytes.
- **Symptom**: The truncation is based on `max_output_bytes` (65536 from config) but `len(output)` measures characters, not bytes. A string with all 4-byte characters could be 260KB at the 65536-character mark. Not a serious issue since it's a soft cap, but the naming is misleading.
- **Impact**: **LOW-MEDIUM.** Misleading cap -- may allow larger-than-intended output.
- **Current handling**: Character-based truncation labeled as byte-based.
- **Suggested fix**: Use `len(output.encode('utf-8'))` for true byte measurement, or rename to `max_output_chars`.

### M6: `pkill -f` in `stop_repl()` may kill wrong processes

- **File:Line**: `container_manager.py:274-283`
- **Trigger**: `pkill -f repl-{repl_index}.sock` matches any process whose command line contains that string. If there are other processes or other containers with similar socket names, they may be killed.
- **Symptom**: Wrong REPL process killed in the container. Since the pkill is scoped to `docker exec container_name`, it only affects processes in that container, limiting the blast radius. But within the container, a REPL named `repl-0.sock` could match a process argument containing that string in other contexts.
- **Impact**: **MEDIUM.** Limited blast radius due to Docker container scoping.
- **Current handling**: `pkill -f` is a greedy match.
- **Suggested fix**: Use a more specific signal mechanism (PID file, or send a shutdown message over the IPC socket before killing).

### M7: `decode()` has no error handling for malformed JSON

- **File:Line**: `ipc_protocol.py:63-65`
- **Trigger**: Corrupted message on the socket (partial write, binary garbage, truncated JSON).
- **Symptom**: `json.loads(line.strip())` raises `json.JSONDecodeError` which propagates up uncaught through `IpcHost.send_execute()` and `IpcHost.health_check()`. In `send_execute()`, this becomes an unhandled exception that propagates to `container_manager.execute_code()`, which also doesn't catch it, ultimately reaching `server.py:126` where it's caught as a generic `Exception`.
- **Impact**: **MEDIUM.** The error is eventually caught, but the REPL handle remains in the cache in a potentially corrupt state (partial message consumed, reader position unknown).
- **Current handling**: Caught at the top level in `server.py`, but intermediate state is not cleaned up.
- **Suggested fix**: Add try/except around `decode()` in `send_execute()` and `health_check()`, returning an error result and flagging the connection as potentially corrupt.

### M8: Container-side runtime has no timeout on code execution

- **File:Line**: `sandbox_runtime/runtime.py:74`, `sandbox_runtime/executor.py:24-70`
- **Trigger**: User code runs an infinite loop, or a very long computation.
- **Symptom**: The host-side timeout (via `asyncio.wait_for` in `ipc_host.py:84`) fires, but the container keeps running the code. The REPL process is stuck. See H4 for the cascading impact.
- **Impact**: **MEDIUM.** Combined with H4, this creates ghost messages and response mismatches.
- **Current handling**: Host-side timeout only. No container-side timeout.
- **Suggested fix**: Add `signal.alarm()` or `asyncio.wait_for()` around `exec()` in the executor, or use a watchdog thread.

### M9: `_locks` dict grows unboundedly

- **File:Line**: `container_manager.py:101-103`
- **Trigger**: Many unique `agent_id` values over the server's lifetime. Each gets a new `asyncio.Lock()` entry.
- **Symptom**: Memory leak -- `asyncio.Lock` objects accumulate. While each is small, over thousands of agents this adds up.
- **Impact**: **MEDIUM.** Slow memory growth. Partially mitigated by `stop_repl()` (line 289) which cleans up locks.
- **Current handling**: `stop_repl()` cleans up, but only if the agent is explicitly stopped. Agents that just disappear (session ends) leave orphan locks.
- **Suggested fix**: Clean up locks in the TTL cleanup loop, or use a `weakref`-based cache.

---

## Low Severity (Cosmetic / Future)

### L1: `kernel_manager.py` is dead code

- **File:Line**: `kernel_manager.py:1-424` (entire file)
- **Trigger**: N/A -- never imported.
- **Symptom**: None at runtime. But it creates confusion -- developers may think it's in use.
- **Impact**: **LOW.** Maintenance burden, confusion.
- **Current handling**: Not imported anywhere.
- **Suggested fix**: Delete the file or move to an `archive/` directory.

### L2: `tool_implementations/` are unused

- **File:Line**: All 13 files in `tool_implementations/`
- **Trigger**: N/A -- none are imported by `server.py`.
- **Symptom**: None. These appear to be from the previous 15-tool architecture mentioned in the server.py docstring.
- **Impact**: **LOW.** Dead code, maintenance burden.
- **Current handling**: Not imported.
- **Suggested fix**: Delete or archive.

### L3: `_detect_project_root()` runs at module load time

- **File:Line**: `server.py:38-51, 76`
- **Trigger**: Module import. `PROJECT_ROOT` is computed once at import time from the CWD or git root.
- **Symptom**: If the server is started from a different directory than the project, `PROJECT_ROOT` is wrong. Since MCP servers are typically launched by the Claude CLI from the user's project directory, this usually works. But if launched from a system-level service, it would mount the wrong directory.
- **Impact**: **LOW.** Only matters for non-standard launch configurations.
- **Current handling**: Falls back to CWD.
- **Suggested fix**: Allow PROJECT_ROOT override via environment variable.

### L4: `config.json` is read synchronously at import time

- **File:Line**: `server.py:34-35`
- **Trigger**: Module import. If `config.json` is missing or malformed, the entire server crashes on startup with an unhandled `FileNotFoundError` or `json.JSONDecodeError`.
- **Symptom**: MCP server fails to start. Agent gets "MCP server not available" error.
- **Impact**: **LOW.** This is a startup-time issue, not a runtime issue. But the error message is unhelpful.
- **Current handling**: No try/except around config loading.
- **Suggested fix**: Add try/except with a clear error message.

### L5: `_ttl_cleanup_loop()` exception handling is too broad

- **File:Line**: `server.py:186-188`
- **Trigger**: Any exception in `cleanup_idle_containers()`.
- **Symptom**: Exception is logged but the loop continues. This is correct behavior (don't crash the cleanup loop), but if the exception is persistent (e.g., Docker daemon down), the log will fill with repeated error messages every `ttl/2` seconds (300s by default).
- **Impact**: **LOW.** Log noise.
- **Current handling**: Log and continue, which is reasonable.
- **Suggested fix**: Add exponential backoff on repeated errors.

### L6: No graceful shutdown handler

- **File:Line**: `server.py:202-205`
- **Trigger**: Server process receives SIGTERM or SIGINT.
- **Symptom**: All containers are left running. Sockets are left on disk in `/tmp/ptc-ipc/`. No cleanup happens.
- **Impact**: **LOW.** Docker containers persist with `sleep infinity` until manually cleaned up or the Docker daemon is restarted. Sockets in `/tmp` are cleaned up on reboot.
- **Current handling**: None.
- **Suggested fix**: Register signal handlers that call `container_manager.stop_all()`.

### L7: Socket directory `/tmp/ptc-ipc` is world-readable

- **File:Line**: `config.json:23`, `container_manager.py:200`
- **Trigger**: Any user on the system can read/write to `/tmp/ptc-ipc/`.
- **Symptom**: Another user could connect to the Unix socket and send execute commands, or read execution results. Security concern on multi-user systems.
- **Impact**: **LOW.** Only matters on shared machines.
- **Current handling**: Default `/tmp` permissions.
- **Suggested fix**: Use `tempfile.mkdtemp()` with restrictive permissions, or use `$XDG_RUNTIME_DIR`.

### L8: Dockerfile uses `USER ptcuser` but runtime mounts are owned by host user

- **File:Line**: `Dockerfile:17`, `container_manager.py:222-227`
- **Trigger**: Container runs as `ptcuser` (uid 1000 typically), but the mounted volumes (`/workspace`, `/ptc_ipc`) are owned by the host user's UID.
- **Symptom**: If the host user's UID doesn't match `ptcuser`'s UID inside the container, file operations on `/workspace` or socket operations on `/ptc_ipc` may fail with `PermissionError`.
- **Impact**: **LOW.** Usually works because both are UID 1000 on typical Linux setups.
- **Current handling**: None.
- **Suggested fix**: Pass `--user $(id -u):$(id -g)` to `docker run`, or create the container user with matching UID.

### L9: `_namespace_size_kb()` is called twice during eviction

- **File:Line**: `sandbox_runtime/executor.py:115, 62`
- **Trigger**: Every code execution calls `_evict_if_over_limit()` which calls `_namespace_size_kb()`. The execute method also returns `_namespace_size_kb()` in its return tuple. So the namespace is measured 2-3 times per execution.
- **Impact**: **LOW.** Performance -- iterates entire namespace multiple times. Only matters for very large namespaces.
- **Current handling**: No caching.
- **Suggested fix**: Cache the size result or compute it once and pass it through.

### L10: `_wait_for_repl_ready` uses polling with no jitter

- **File:Line**: `container_manager.py:349-364`
- **Trigger**: Multiple containers starting simultaneously (parallel agent creation).
- **Symptom**: All polling loops have the same interval schedule (starting at 50ms, growing to 200ms). On a loaded system, this creates synchronized polling bursts.
- **Impact**: **LOW.** Minor performance impact.
- **Current handling**: Exponential backoff without jitter.
- **Suggested fix**: Add random jitter to the sleep interval.

---

## IPC Protocol-Specific Issues

### P1: NDJSON protocol has no message size validation on send

- **File:Line**: `ipc_protocol.py:58-60`
- **Trigger**: Agent sends very large code strings (>1MB). `encode()` creates a JSON line with no size check.
- **Symptom**: The `asyncio.start_unix_server` limit is set to 1MB (`limit=1_048_576` in `ipc_host.py:52`). If the encoded message exceeds this, `readline()` on the container side will read a partial line, producing a `json.JSONDecodeError` when decoded. The container-side `runtime.py` does not catch this error in its main loop (line 68), causing the entire REPL process to crash.
- **Impact**: **MEDIUM.** Single oversized message kills the REPL process. See C1 for cascading impact.
- **Current handling**: `MAX_MESSAGE_SIZE = 1_048_576` constant exists but is never enforced.
- **Suggested fix**: Check `len(encoded) <= MAX_MESSAGE_SIZE` in `encode()` and raise `ValueError` if exceeded. Add try/except around `decode()` in `runtime.py`.

### P2: Container-side `runtime.py` main loop has no error recovery

- **File:Line**: `sandbox_runtime/runtime.py:62-82`
- **Trigger**: Any unhandled exception in the main loop (e.g., `JSONDecodeError` from malformed message, `KeyError` from missing `exec_id` field).
- **Symptom**: The `while True` loop in `run()` does not have a try/except. Any exception crashes the REPL process. The host side sees `Connection closed` on the next `send_execute()`.
- **Impact**: **MEDIUM.** One malformed message kills the REPL permanently.
- **Current handling**: None. The only try/except is in `main()` (line 90-93) for cleanup.
- **Suggested fix**: Wrap the message handling in the while loop with try/except, logging the error and continuing.

### P3: No exec_id validation in responses

- **File:Line**: `ipc_host.py:83-103`
- **Trigger**: Response arrives with a different `exec_id` than what was sent (due to H4 ghost messages, or concurrent execution in H2).
- **Symptom**: `send_execute()` reads the first available line from the socket and returns it, regardless of whether its `exec_id` matches. The caller gets results from a different execution.
- **Impact**: **MEDIUM.** Wrong results returned silently.
- **Current handling**: No exec_id matching.
- **Suggested fix**: Validate `result.get("exec_id") == exec_id` and discard/re-read if mismatch.

---

## Race Conditions

### R1: `get_or_create_repl()` has no lock -- concurrent calls for same agent_id

- **File:Line**: `container_manager.py:70-93`
- **Trigger**: Two concurrent `ptc_execute` calls for the same `agent_id` arrive before the first one finishes `get_or_create_repl()`.
- **Symptom**: Both calls see `agent_id not in self._agent_to_container` and both proceed to create containers and REPLs. One overwrites the other in the tracking dicts. Orphaned container/REPL from the loser.
- **Impact**: **MEDIUM.** Resource leak, potential confusion. The per-agent lock in `execute_code()` doesn't help because it's created AFTER `get_or_create_repl()` completes.
- **Current handling**: None.
- **Suggested fix**: Add an async lock around `get_or_create_repl()`, or use `setdefault` patterns for atomic dict operations.

### R2: `stop_container()` vs concurrent `execute_code()`

- **File:Line**: `container_manager.py:147-168` vs `container_manager.py:99-111`
- **Trigger**: TTL cleanup calls `stop_container()` while `execute_code()` is in progress for that container.
- **Symptom**: `stop_container()` removes the container from tracking and calls `docker rm -f`. Meanwhile, `execute_code()` is waiting for an IPC response. The IPC response never comes (connection closed), and the error bubbles up as "Connection closed".
- **Impact**: **MEDIUM.** In practice, the `repls == 0` guard in `cleanup_idle_containers` prevents this for active containers. But `stop_all()` has no such guard.
- **Current handling**: Partial -- TTL cleanup checks `repls == 0`.
- **Suggested fix**: Acquire per-agent locks in `stop_container()` before stopping each REPL.

### R3: `_handle_client` can be called concurrently by two REPL processes

- **File:Line**: `ipc_host.py:56-64`
- **Trigger**: Two REPL processes connect to the same socket nearly simultaneously (e.g., old process not yet killed, new process starting).
- **Symptom**: `_handle_client` is a callback that stores reader/writer on instance. Second call overwrites first. No locking, no rejection of the second connection.
- **Impact**: **MEDIUM.** See H6.
- **Current handling**: None.
- **Suggested fix**: Reject additional connections after the first, or close the old one first.

---

## Summary Table

| ID | Severity | Category | File | Description |
|----|----------|----------|------|-------------|
| C1 | Critical | Connection | container_manager.py:70-76 | `get_or_create_repl()` returns stale REPL handles with dead connections; `execute_code_with_recovery()` exists but is never called |
| C2 | Critical | Container | container_manager.py:235-240 | `_create_container()` ignores `docker run` exit code; ghost containers tracked |
| C3 | Critical | Error | ipc_host.py:73-74 | `assert` used for connection validation; fails silently with `-O` flag |
| C4 | Critical | Resource | container_manager.py:366-432 | Failed REPL start leaks container + IPC host socket |
| C5 | Critical | REPL Pool | container_manager.py:376 | `repl_index` collision after stop/restart; socket name reuse race |
| H1 | High | Resource | container_manager.py (missing) | `max_containers` config is never enforced |
| H2 | High | Race | sandbox_runtime/runtime.py:74 | `create_task()` allows concurrent exec in shared namespace |
| H3 | High | IPC | ipc_host.py:66-124 | Health check and execute share reader; response interleaving |
| H4 | High | Timeout | ipc_host.py:83-90 | Timeout leaves ghost response in socket buffer; mismatched results |
| H5 | High | REPL Pool | container_manager.py:177-183 | `globals().clear()` destroys `__builtins__`; REPL permanently broken |
| H6 | High | Connection | ipc_host.py:56-64 | Second connection silently replaces first; no close, leaked FD |
| H7 | Medium-High | TTL | container_manager.py:99-111 | `last_used_at` not updated during execution; TTL race window |
| M1 | Medium | Diagnostic | container_manager.py:390-402 | `docker exec -d` hides REPL startup failures |
| M2 | Medium | Performance | event_logger.py:45-46 | Synchronous file I/O in async context; unbounded log growth |
| M3 | Medium | Memory | sandbox_runtime/executor.py:109-149 | `sys.getsizeof()` underestimates deep object size |
| M4 | Medium | Correctness | sandbox_runtime/executor.py:72-83 | Naive `textwrap.indent` breaks async code edge cases |
| M5 | Low-Medium | Correctness | server.py:67-73 | `_cap_output()` counts chars not bytes despite byte-named limit |
| M6 | Medium | Correctness | container_manager.py:274-283 | `pkill -f` may match unintended processes |
| M7 | Medium | IPC | ipc_protocol.py:63-65 | `decode()` has no JSON error handling |
| M8 | Medium | Timeout | sandbox_runtime/executor.py:24-70 | No container-side timeout; REPL stuck on infinite loops |
| M9 | Medium | Resource | container_manager.py:101-103 | `_locks` dict grows unboundedly for departed agents |
| P1 | Medium | IPC | ipc_protocol.py:58-60 | No message size validation; oversized message crashes REPL |
| P2 | Medium | IPC | sandbox_runtime/runtime.py:62-82 | No error recovery in main loop; one bad message kills REPL |
| P3 | Medium | IPC | ipc_host.py:83-103 | No exec_id validation; wrong results returned silently |
| R1 | Medium | Race | container_manager.py:70-93 | No lock on `get_or_create_repl()`; duplicate container creation |
| R2 | Medium | Race | container_manager.py:147-168 | `stop_container()` races with `execute_code()` |
| R3 | Medium | Race | ipc_host.py:56-64 | Concurrent REPL connections silently overwrite each other |
| L1 | Low | Dead Code | kernel_manager.py | Entire file is unused |
| L2 | Low | Dead Code | tool_implementations/ | All 13 tool files are unused |
| L3 | Low | Config | server.py:76 | `PROJECT_ROOT` computed once at import time |
| L4 | Low | Config | server.py:34-35 | Config loading has no error handling |
| L5 | Low | Logging | server.py:186-188 | TTL cleanup logs repeated errors without backoff |
| L6 | Low | Lifecycle | server.py:202-205 | No graceful shutdown; containers and sockets leak on exit |
| L7 | Low | Security | config.json:23 | Socket directory is world-readable |
| L8 | Low | Permissions | Dockerfile:17 | UID mismatch between container user and host mounts |
| L9 | Low | Performance | sandbox_runtime/executor.py:115 | Namespace size computed multiple times per execution |
| L10 | Low | Performance | container_manager.py:349-364 | Polling without jitter causes synchronized bursts |

---

## Top 5 Recommended Fixes (by impact)

1. **Wire `execute_code_with_recovery()` into `server.py`** (fixes C1). This is the single highest-impact fix -- it enables self-healing when REPLs die. Alternatively, add a health check fallback inside `execute_code()` itself.

2. **Check `docker run` exit code in `_create_container()`** (fixes C2). A 2-line fix that prevents ghost containers from polluting the tracking state.

3. **Add exec_id validation + socket drain after timeout** (fixes H4, P3). After timeout, drain any pending response. On next execute, validate that the response's exec_id matches. This prevents the cascading "shifted response" failure mode.

4. **Serialize execution in container-side runtime** (fixes H2). Change `asyncio.create_task(_handle_execute(...))` to `await _handle_execute(...)`. This prevents concurrent namespace corruption without needing complex locking.

5. **Add lock to `get_or_create_repl()` + enforce `max_containers`** (fixes R1, H1). Add an async lock and a container count check to prevent race conditions and resource exhaustion.

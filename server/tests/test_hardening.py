"""Tests for PTC MCP server hardening fixes.

Covers:
  C1  — Recovery wiring (server.py → execute_code_with_recovery)
  C2  — Docker exit code check (_create_container raises on non-zero)
  C3  — Assert replacement (RuntimeError, not AssertionError, on disconnect)
  C4  — Cleanup on REPL start failure (ipc.stop() called)
  C5  — Monotonic repl index counter
  H1  — Max containers enforced from config
  H2  — Serialised execution (asyncio.Lock, not create_task)
  H4  — exec_id validation & _pending_responses
  H5  — Builtins preservation in reset_namespace
  H6  — Old connection closed on new client connect
  H7  — last_used_at updated after execute_code
  P2  — Runtime survives decode error and unknown message types
  Pulse — pulse_check keep/stop/dry-run/session-filter
  Label — ptc.session_id Docker label on container create
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import pytest

# SERVER_DIR added to sys.path by conftest.py
SERVER_DIR = Path(__file__).parent.parent

from container_manager import ContainerInfo, ContainerManager, ReplHandle  # noqa: E402
from ipc_host import IpcHost  # noqa: E402


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _mock_event_logger() -> MagicMock:
    """Mock PtcEventLogger — no disk I/O."""
    m = MagicMock()
    for method in (
        "log_container_create",
        "log_repl_start",
        "log_exec_start",
        "log_exec_complete",
        "log_exec_error",
        "log_container_handoff",
    ):
        setattr(m, method, Mock())
    return m


BASE_CONFIG: dict = {
    "resource_limits": {
        "memory_mb": 512,
        "cpu_cores": 1,
        "timeout_seconds": 30,
        "max_containers": 20,
        "disk_mb": 256,
        "max_output_bytes": 65536,
    },
    "repl_pool": {
        "max_repls_per_container": 6,
        "repl_start_timeout_seconds": 5,
    },
    "docker": {
        "image": "ptc-sandbox:latest",
        "role_image_pattern": "ptc-{role}:latest",
        "network_mode": "bridge",
        "container_prefix": "ptc",
    },
    "ipc": {"socket_dir": "/tmp/ptc-ipc-test"},
    "observability": {
        "log_file": "/tmp/ptc-test.jsonl",
        "debug_log_code": False,
        "result_preview_chars": 200,
    },
}


def _make_cm(config: dict | None = None) -> ContainerManager:
    return ContainerManager(
        config=config or BASE_CONFIG,
        project_root="/workspace",
        event_logger=_mock_event_logger(),
    )


def _make_container(name: str = "ptc-test-abc12345", role: str = "tester") -> ContainerInfo:
    now = datetime.now(timezone.utc)
    return ContainerInfo(
        container_name=name,
        role=role,
        created_at=now,
        last_used_at=now,
    )


def _make_repl(
    agent_id: str = "agent-1",
    repl_index: int = 0,
    ipc: object | None = None,
) -> ReplHandle:
    if ipc is None:
        ipc = MagicMock()
        ipc.health_check = AsyncMock(return_value=True)
        ipc.send_execute = AsyncMock(
            return_value={"type": "complete", "exec_id": "e-x", "stdout": "ok", "stderr": ""}
        )
        ipc.stop = AsyncMock()
    return ReplHandle(
        agent_id=agent_id,
        repl_index=repl_index,
        ipc=ipc,
        started_at=datetime.now(timezone.utc),
    )


def _make_proc(returncode: int = 0, stdout: bytes = b"cid\n", stderr: bytes = b"") -> AsyncMock:
    """Mock asyncio subprocess."""
    proc = AsyncMock()
    proc.returncode = returncode
    proc.communicate = AsyncMock(return_value=(stdout, stderr))
    proc.wait = AsyncMock()
    return proc


# ---------------------------------------------------------------------------
# C1 — Recovery wiring
# ---------------------------------------------------------------------------


class TestRecoveryWiring:
    """C1: server.py routes through execute_code_with_recovery."""

    def test_server_source_calls_recovery_not_bare_execute(self) -> None:
        """ptc_execute in server.py must call execute_code_with_recovery."""
        source = (SERVER_DIR / "server.py").read_text()
        # Find the ptc_execute tool handler
        assert "execute_code_with_recovery" in source
        # Verify that inside ptc_execute the recovery variant is used
        lines = source.splitlines()
        in_tool = False
        found = False
        for line in lines:
            if "async def ptc_execute" in line:
                in_tool = True
            elif in_tool and line.startswith("@") and "mcp.tool" in line:
                in_tool = False
            elif in_tool and "execute_code_with_recovery" in line:
                found = True
        assert found, "ptc_execute should call execute_code_with_recovery"

    @pytest.mark.asyncio
    async def test_recovery_restarts_unhealthy_repl(self) -> None:
        """Unhealthy REPL triggers stop_repl + _start_repl_in_container."""
        cm = _make_cm()
        container = _make_container()

        unhealthy_ipc = MagicMock()
        unhealthy_ipc.health_check = AsyncMock(return_value=False)
        unhealthy_ipc.stop = AsyncMock()

        repl = _make_repl(agent_id="a1", ipc=unhealthy_ipc)
        container.repls["a1"] = repl
        cm._containers[container.container_name] = container
        cm._agent_to_container["a1"] = container.container_name

        new_repl = _make_repl(agent_id="a1", repl_index=1)

        with (
            patch.object(cm, "stop_repl", AsyncMock()) as mock_stop,
            patch.object(cm, "_start_repl_in_container", AsyncMock(return_value=new_repl)),
            patch.object(
                cm,
                "execute_code",
                AsyncMock(return_value={"type": "complete", "stdout": "hi", "stderr": ""}),
            ),
        ):
            await cm.execute_code_with_recovery("a1", "print('hi')", 10)

        mock_stop.assert_called_once_with("a1")

    @pytest.mark.asyncio
    async def test_recovery_prepends_repl_restarted_warning(self) -> None:
        """After REPL restart the output contains 'REPL RESTARTED'."""
        cm = _make_cm()
        container = _make_container()

        unhealthy_ipc = MagicMock()
        unhealthy_ipc.health_check = AsyncMock(return_value=False)
        unhealthy_ipc.stop = AsyncMock()

        repl = _make_repl(agent_id="a1", ipc=unhealthy_ipc)
        container.repls["a1"] = repl
        cm._containers[container.container_name] = container
        cm._agent_to_container["a1"] = container.container_name

        new_repl = _make_repl(agent_id="a1", repl_index=1)
        original_stdout = "user output here"

        with (
            patch.object(cm, "stop_repl", AsyncMock()),
            patch.object(cm, "_start_repl_in_container", AsyncMock(return_value=new_repl)),
            patch.object(
                cm,
                "execute_code",
                AsyncMock(
                    return_value={"type": "complete", "stdout": original_stdout, "stderr": ""}
                ),
            ),
        ):
            result = await cm.execute_code_with_recovery("a1", "x=1", 10)

        assert "REPL RESTARTED" in result["stdout"]
        assert original_stdout in result["stdout"]

    @pytest.mark.asyncio
    async def test_recovery_skips_restart_when_healthy(self) -> None:
        """Healthy REPL → execute_code called directly, no stop_repl."""
        cm = _make_cm()
        container = _make_container()

        healthy_ipc = MagicMock()
        healthy_ipc.health_check = AsyncMock(return_value=True)
        healthy_ipc.send_execute = AsyncMock(
            return_value={"type": "complete", "exec_id": "e-x", "stdout": "ok", "stderr": ""}
        )

        repl = _make_repl(agent_id="a1", ipc=healthy_ipc)
        container.repls["a1"] = repl
        cm._containers[container.container_name] = container
        cm._agent_to_container["a1"] = container.container_name
        cm._locks["a1"] = asyncio.Lock()

        with patch.object(cm, "stop_repl", AsyncMock()) as mock_stop:
            result = await cm.execute_code_with_recovery("a1", "print('hi')", 10)

        mock_stop.assert_not_called()
        assert result["type"] == "complete"
        assert "REPL RESTARTED" not in result.get("stdout", "")


# ---------------------------------------------------------------------------
# C2 — Docker exit code check
# ---------------------------------------------------------------------------


class TestDockerExitCodeCheck:
    """C2: _create_container raises on non-zero docker exit; adds on zero."""

    @pytest.mark.asyncio
    async def test_create_container_raises_on_docker_failure(self) -> None:
        """Non-zero exit → RuntimeError raised, container NOT added to tracking."""
        cm = _make_cm()
        mock_proc = _make_proc(returncode=1, stderr=b"no such image")

        with (
            patch("asyncio.create_subprocess_exec", return_value=mock_proc),
            patch("pathlib.Path.mkdir"),
            patch("pathlib.Path.exists", return_value=False),
        ):
            with pytest.raises(RuntimeError, match="Failed to create container"):
                await cm._create_container("tester")

        assert len(cm._containers) == 0

    @pytest.mark.asyncio
    async def test_create_container_succeeds_on_zero_exit(self) -> None:
        """Zero exit → container added to _containers."""
        cm = _make_cm()
        mock_proc = _make_proc(returncode=0, stdout=b"cid123\n")

        with (
            patch("asyncio.create_subprocess_exec", return_value=mock_proc),
            patch("pathlib.Path.mkdir"),
            patch("pathlib.Path.exists", return_value=False),
        ):
            container = await cm._create_container("tester")

        assert container.container_name in cm._containers
        assert len(cm._containers) == 1


# ---------------------------------------------------------------------------
# C3 — Assert replacement
# ---------------------------------------------------------------------------


class TestAssertReplacement:
    """C3: send_execute raises RuntimeError (not AssertionError) when not connected."""

    @pytest.mark.asyncio
    async def test_send_execute_raises_runtime_error_when_disconnected(self) -> None:
        """IpcHost.send_execute raises RuntimeError when _writer is None."""
        ipc = IpcHost(socket_path="/tmp/test-c3.sock", event_logger=_mock_event_logger())
        with pytest.raises(RuntimeError):
            await ipc.send_execute("e-abc", "print('x')", 5)

    @pytest.mark.asyncio
    async def test_no_assertion_error_on_disconnect(self) -> None:
        """Specifically NOT an AssertionError."""
        ipc = IpcHost(socket_path="/tmp/test-c3b.sock", event_logger=_mock_event_logger())
        try:
            await ipc.send_execute("e-abc", "print('x')", 5)
        except AssertionError:
            pytest.fail("send_execute raised AssertionError — must be RuntimeError")
        except RuntimeError:
            pass  # expected

    @pytest.mark.asyncio
    async def test_error_message_includes_socket_path(self) -> None:
        """RuntimeError message contains the socket path for debuggability."""
        sock = "/tmp/ptc-ipc/my-container/repl-7.sock"
        ipc = IpcHost(socket_path=sock, event_logger=_mock_event_logger())
        with pytest.raises(RuntimeError) as exc:
            await ipc.send_execute("e-abc", "print('x')", 5)
        assert sock in str(exc.value)


# ---------------------------------------------------------------------------
# C4 — Cleanup on REPL start failure
# ---------------------------------------------------------------------------


class TestReplStartFailureCleanup:
    """C4: ipc.stop() is called when _start_repl_in_container fails."""

    @pytest.mark.asyncio
    async def test_repl_start_failure_cleans_up_ipc(self) -> None:
        """RuntimeError from _wait_for_repl_ready causes ipc.stop()."""
        cm = _make_cm()
        container = _make_container()
        cm._containers[container.container_name] = container

        mock_ipc = AsyncMock()
        mock_ipc.start = AsyncMock()
        mock_ipc.stop = AsyncMock()

        with (
            patch("container_manager.IpcHost", return_value=mock_ipc),
            patch("asyncio.create_subprocess_exec", return_value=_make_proc()),
            patch.object(
                cm,
                "_wait_for_repl_ready",
                AsyncMock(side_effect=RuntimeError("REPL not ready")),
            ),
        ):
            with pytest.raises(RuntimeError, match="REPL not ready"):
                await cm._start_repl_in_container(container, "a1")

        mock_ipc.stop.assert_called_once()

    @pytest.mark.asyncio
    async def test_repl_start_failure_does_not_track_agent(self) -> None:
        """Failed REPL start must not add the agent to _agent_to_container."""
        cm = _make_cm()
        container = _make_container()
        cm._containers[container.container_name] = container

        mock_ipc = AsyncMock()
        mock_ipc.start = AsyncMock()
        mock_ipc.stop = AsyncMock()

        with (
            patch("container_manager.IpcHost", return_value=mock_ipc),
            patch("asyncio.create_subprocess_exec", return_value=_make_proc()),
            patch.object(
                cm,
                "_wait_for_repl_ready",
                AsyncMock(side_effect=RuntimeError("REPL not ready")),
            ),
        ):
            with pytest.raises(RuntimeError):
                await cm._start_repl_in_container(container, "a1")

        assert "a1" not in cm._agent_to_container
        assert "a1" not in container.repls


# ---------------------------------------------------------------------------
# C5 — Monotonic counter
# ---------------------------------------------------------------------------


class TestMonotonicCounter:
    """C5: _repl_counter never resets or decrements."""

    @pytest.mark.asyncio
    async def test_repl_index_is_monotonically_increasing(self) -> None:
        """Indices across consecutive _start_repl_in_container calls are 0, 1, 2."""
        cm = _make_cm()
        container = _make_container()
        cm._containers[container.container_name] = container

        mock_ipc = AsyncMock()
        mock_ipc.start = AsyncMock()
        mock_ipc.stop = AsyncMock()

        async def noop_wait(_ipc: object, _timeout: float) -> None:
            pass

        with (
            patch("container_manager.IpcHost", return_value=mock_ipc),
            patch("asyncio.create_subprocess_exec", return_value=_make_proc()),
            patch.object(cm, "_wait_for_repl_ready", noop_wait),
        ):
            r0 = await cm._start_repl_in_container(container, "a0")
            r1 = await cm._start_repl_in_container(container, "a1")

        # Remove a0 from tracking (simulating stop_repl cleanup)
        del container.repls["a0"]
        cm._agent_to_container.pop("a0", None)

        with (
            patch("container_manager.IpcHost", return_value=mock_ipc),
            patch("asyncio.create_subprocess_exec", return_value=_make_proc()),
            patch.object(cm, "_wait_for_repl_ready", noop_wait),
        ):
            r2 = await cm._start_repl_in_container(container, "a2")

        assert r0.repl_index == 0
        assert r1.repl_index == 1
        assert r2.repl_index == 2  # NOT 0, even though a0 was stopped

    @pytest.mark.asyncio
    async def test_stop_repl_does_not_decrement_counter(self) -> None:
        """stop_repl does not touch _repl_counter."""
        cm = _make_cm()
        container = _make_container()

        mock_ipc = MagicMock()
        mock_ipc.stop = AsyncMock()

        repl = _make_repl(agent_id="a1", repl_index=3, ipc=mock_ipc)
        container.repls["a1"] = repl
        cm._containers[container.container_name] = container
        cm._agent_to_container["a1"] = container.container_name

        cm._repl_counter = 4  # already allocated 0-3

        with patch("asyncio.create_subprocess_exec", return_value=_make_proc()):
            await cm.stop_repl("a1")

        assert cm._repl_counter == 4  # unchanged


# ---------------------------------------------------------------------------
# H1 — Max containers
# ---------------------------------------------------------------------------


class TestMaxContainers:
    """H1: Container limit enforced; reads value from config."""

    @pytest.mark.asyncio
    async def test_max_containers_enforced(self) -> None:
        """At limit, get_or_create_repl raises RuntimeError.

        Containers are filled with active REPLs so the idle-reuse path (step 3
        in get_or_create_repl) doesn't fire before the limit check (step 4).
        """
        cfg = {**BASE_CONFIG, "resource_limits": {**BASE_CONFIG["resource_limits"], "max_containers": 2}}
        cm = _make_cm(cfg)

        for i in range(2):
            container = _make_container(f"ptc-tester-{i:08d}")
            # Give each container an active REPL so step-3 (idle reuse) is skipped
            container.repls[f"existing-agent-{i}"] = _make_repl(f"existing-agent-{i}", i)
            cm._containers[container.container_name] = container
            cm._agent_to_container[f"existing-agent-{i}"] = container.container_name

        with pytest.raises(RuntimeError, match="Container limit reached"):
            await cm.get_or_create_repl("new-agent", "tester")

    @pytest.mark.asyncio
    async def test_max_containers_reads_from_config(self) -> None:
        """Limit value comes from config, not hardcoded."""
        cfg = {**BASE_CONFIG, "resource_limits": {**BASE_CONFIG["resource_limits"], "max_containers": 3}}
        cm = _make_cm(cfg)

        for i in range(3):
            container = _make_container(f"ptc-tester-{i:08d}")
            container.repls[f"existing-agent-{i}"] = _make_repl(f"existing-agent-{i}", i)
            cm._containers[container.container_name] = container
            cm._agent_to_container[f"existing-agent-{i}"] = container.container_name

        with pytest.raises(RuntimeError) as exc:
            await cm.get_or_create_repl("new-agent", "tester")

        # Error message should mention the configured limit (3)
        assert "3" in str(exc.value)

    @pytest.mark.asyncio
    async def test_below_max_containers_does_not_raise_limit_error(self) -> None:
        """Below limit → container created successfully, agent tracked."""
        cfg = {**BASE_CONFIG, "resource_limits": {**BASE_CONFIG["resource_limits"], "max_containers": 5}}
        cm = _make_cm(cfg)

        # Only 1 container — well below limit of 5
        cm._containers["ptc-tester-existing"] = _make_container("ptc-tester-existing")

        mock_ipc = AsyncMock()
        mock_ipc.start = AsyncMock()
        mock_ipc.stop = AsyncMock()

        with (
            patch("asyncio.create_subprocess_exec", return_value=_make_proc()),
            patch("pathlib.Path.mkdir"),
            patch("pathlib.Path.exists", return_value=False),
            patch("container_manager.IpcHost", return_value=mock_ipc),
            patch.object(cm, "_wait_for_repl_ready", AsyncMock()),
        ):
            repl = await cm.get_or_create_repl("new-agent", "unique-role-xyz")

        assert repl is not None
        assert "new-agent" in cm._agent_to_container


# ---------------------------------------------------------------------------
# H2 — Serialised execution
# ---------------------------------------------------------------------------


class TestSerializedExecution:
    """H2: execute_code uses asyncio.Lock for serial per-agent dispatch."""

    @pytest.mark.asyncio
    async def test_execute_code_serializes_same_agent(self) -> None:
        """Two concurrent execute_code calls for same agent don't interleave."""
        cm = _make_cm()
        container = _make_container()

        call_order: list[str] = []

        async def tracking_send(exec_id: str, code: str, _timeout: int) -> dict:
            call_order.append(f"start-{code}")
            await asyncio.sleep(0.05)
            call_order.append(f"end-{code}")
            return {"type": "complete", "exec_id": exec_id, "stdout": "ok", "stderr": ""}

        mock_ipc = MagicMock()
        mock_ipc.send_execute = AsyncMock(side_effect=tracking_send)

        repl = _make_repl(agent_id="a1", ipc=mock_ipc)
        container.repls["a1"] = repl
        cm._containers[container.container_name] = container
        cm._agent_to_container["a1"] = container.container_name

        await asyncio.gather(
            cm.execute_code("a1", "first", 5),
            cm.execute_code("a1", "second", 5),
        )

        # With per-agent lock, calls must not interleave:
        # pattern is [start-X, end-X, start-Y, end-Y]
        assert len(call_order) == 4
        first_task = call_order[0].removeprefix("start-")
        assert call_order[1] == f"end-{first_task}"

    @pytest.mark.asyncio
    async def test_runtime_processes_execute_sequentially(self) -> None:
        """runtime.py awaits _handle_execute — sequential, not concurrent."""
        from sandbox_runtime import runtime

        exec1 = json.dumps({"type": "execute", "exec_id": "e-1", "code": "x=1"}).encode() + b"\n"
        exec2 = json.dumps({"type": "execute", "exec_id": "e-2", "code": "y=2"}).encode() + b"\n"

        call_order: list[str] = []

        async def tracking_handle(
            _executor: object, exec_id: str, _code: str, _writer: object
        ) -> None:
            call_order.append(f"start-{exec_id}")
            await asyncio.sleep(0.02)
            call_order.append(f"end-{exec_id}")

        mock_reader = AsyncMock()
        mock_reader.readline = AsyncMock(side_effect=[exec1, exec2, b""])
        mock_writer = AsyncMock()
        mock_writer.write = Mock()
        mock_writer.drain = AsyncMock()

        with patch.object(runtime, "_handle_execute", side_effect=tracking_handle):
            await runtime.run(mock_reader, mock_writer)

        # Sequential: start-1, end-1, start-2, end-2
        # Concurrent (create_task) would interleave: start-1, start-2, ...
        assert call_order == ["start-e-1", "end-e-1", "start-e-2", "end-e-2"]


# ---------------------------------------------------------------------------
# H4 — exec_id validation
# ---------------------------------------------------------------------------


class TestExecIdValidation:
    """H4: Mismatched exec_id stored in _pending_responses; correct one returned."""

    @pytest.mark.asyncio
    async def test_exec_id_mismatch_stored_in_pending(self) -> None:
        """Response with wrong exec_id goes to _pending_responses; loop continues."""
        ipc = IpcHost(socket_path="/tmp/test-h4.sock", event_logger=_mock_event_logger())

        wrong = json.dumps({"type": "complete", "exec_id": "e-wrong", "stdout": "w", "stderr": ""}) + "\n"
        correct = json.dumps({"type": "complete", "exec_id": "e-right", "stdout": "ok", "stderr": ""}) + "\n"

        mock_reader = AsyncMock()
        mock_reader.readline = AsyncMock(side_effect=[wrong.encode(), correct.encode()])

        mock_writer = AsyncMock()
        mock_writer.write = Mock()
        mock_writer.drain = AsyncMock()

        ipc._reader = mock_reader
        ipc._writer = mock_writer

        result = await ipc.send_execute("e-right", "print('x')", 5)

        assert result["exec_id"] == "e-right"
        assert "e-wrong" in ipc._pending_responses

    @pytest.mark.asyncio
    async def test_correct_exec_id_returned_directly(self) -> None:
        """Matching exec_id is returned immediately; _pending_responses stays empty."""
        ipc = IpcHost(socket_path="/tmp/test-h4b.sock", event_logger=_mock_event_logger())

        resp = json.dumps({"type": "complete", "exec_id": "e-mine", "stdout": "yes", "stderr": ""}) + "\n"

        mock_reader = AsyncMock()
        mock_reader.readline = AsyncMock(return_value=resp.encode())

        mock_writer = AsyncMock()
        mock_writer.write = Mock()
        mock_writer.drain = AsyncMock()

        ipc._reader = mock_reader
        ipc._writer = mock_writer

        result = await ipc.send_execute("e-mine", "1+1", 5)

        assert result["stdout"] == "yes"
        assert len(ipc._pending_responses) == 0

    @pytest.mark.asyncio
    async def test_pending_responses_cleared_on_stop(self) -> None:
        """stop() clears _pending_responses."""
        ipc = IpcHost(socket_path="/tmp/test-h4c.sock", event_logger=_mock_event_logger())
        ipc._pending_responses["e-stale"] = {"type": "complete", "stdout": "old"}

        mock_writer = AsyncMock()
        mock_writer.close = Mock()
        mock_writer.wait_closed = AsyncMock()
        ipc._writer = mock_writer

        mock_server = AsyncMock()
        mock_server.close = Mock()
        mock_server.wait_closed = AsyncMock()
        ipc._server = mock_server

        with patch("os.path.exists", return_value=False):
            await ipc.stop()

        assert len(ipc._pending_responses) == 0


# ---------------------------------------------------------------------------
# H5 — Builtins preservation
# ---------------------------------------------------------------------------


class TestBuiltinsPreservation:
    """H5: reset_namespace preserves __builtins__ across globals().clear()."""

    @pytest.mark.asyncio
    async def test_reset_namespace_code_has_correct_ordering(self) -> None:
        """Save builtins BEFORE clear, restore AFTER — order matters."""
        cm = _make_cm()
        container = _make_container()

        mock_ipc = MagicMock()
        mock_ipc.send_execute = AsyncMock(
            return_value={"type": "complete", "exec_id": "e-r", "stdout": "ok", "stderr": ""}
        )
        repl = _make_repl(agent_id="a1", ipc=mock_ipc)
        container.repls["a1"] = repl
        cm._containers[container.container_name] = container
        cm._agent_to_container["a1"] = container.container_name
        cm._locks["a1"] = asyncio.Lock()

        await cm.reset_namespace("a1")

        code = mock_ipc.send_execute.call_args[0][1]
        # Critical ordering: save → clear → restore
        assert code.index("_ptc_builtins = __builtins__") < code.index("globals().clear()")
        assert code.index("globals().clear()") < code.index("__builtins__ = _ptc_builtins")

    @pytest.mark.asyncio
    async def test_reset_namespace_calls_execute_with_builtins_preservation(self) -> None:
        """execute_code receives code that saves __builtins__ before clear."""
        cm = _make_cm()
        container = _make_container()

        mock_ipc = MagicMock()
        mock_ipc.send_execute = AsyncMock(
            return_value={"type": "complete", "exec_id": "e-r", "stdout": "namespace reset", "stderr": ""}
        )

        repl = _make_repl(agent_id="a1", ipc=mock_ipc)
        container.repls["a1"] = repl
        cm._containers[container.container_name] = container
        cm._agent_to_container["a1"] = container.container_name
        cm._locks["a1"] = asyncio.Lock()

        captured_codes: list[str] = []
        real_execute = cm.execute_code

        async def capturing_execute(agent_id: str, code: str, timeout: int) -> dict:
            captured_codes.append(code)
            return await real_execute(agent_id, code, timeout)

        with patch.object(cm, "execute_code", side_effect=capturing_execute):
            await cm.reset_namespace("a1")

        assert len(captured_codes) == 1
        code = captured_codes[0]
        assert "__builtins__" in code
        assert "globals().clear()" in code


# ---------------------------------------------------------------------------
# H6 — Connection overwrite
# ---------------------------------------------------------------------------


class TestConnectionOverwrite:
    """H6: Second client connection closes the first writer."""

    @pytest.mark.asyncio
    async def test_old_connection_closed_on_new_connect(self) -> None:
        """_handle_client closes old _writer before storing new one."""
        ipc = IpcHost(socket_path="/tmp/test-h6.sock", event_logger=_mock_event_logger())

        old_writer = AsyncMock()
        old_writer.close = Mock()
        old_writer.wait_closed = AsyncMock()

        new_writer = AsyncMock()
        new_reader = AsyncMock()

        await ipc._handle_client(AsyncMock(), old_writer)
        assert ipc._writer is old_writer

        await ipc._handle_client(new_reader, new_writer)

        old_writer.close.assert_called_once()
        assert ipc._writer is new_writer

    @pytest.mark.asyncio
    async def test_first_connection_not_closed_prematurely(self) -> None:
        """No prior connection → writer.close() not called on first connect."""
        ipc = IpcHost(socket_path="/tmp/test-h6b.sock", event_logger=_mock_event_logger())

        writer = AsyncMock()
        writer.close = Mock()

        await ipc._handle_client(AsyncMock(), writer)

        writer.close.assert_not_called()
        assert ipc._writer is writer


# ---------------------------------------------------------------------------
# H7 — last_used_at update
# ---------------------------------------------------------------------------


class TestLastUsedAtUpdate:
    """H7: execute_code updates container.last_used_at."""

    @pytest.mark.asyncio
    async def test_execute_code_updates_last_used_at(self) -> None:
        """container.last_used_at advances after a successful execute_code."""
        cm = _make_cm()
        container = _make_container()
        old_ts = container.last_used_at

        await asyncio.sleep(0.01)  # ensure time advances

        mock_ipc = MagicMock()
        mock_ipc.send_execute = AsyncMock(
            return_value={"type": "complete", "exec_id": "e-t", "stdout": "ok", "stderr": ""}
        )

        repl = _make_repl(agent_id="a1", ipc=mock_ipc)
        container.repls["a1"] = repl
        cm._containers[container.container_name] = container
        cm._agent_to_container["a1"] = container.container_name
        cm._locks["a1"] = asyncio.Lock()

        await cm.execute_code("a1", "1+1", 5)

        assert container.last_used_at > old_ts


# ---------------------------------------------------------------------------
# P2 — Runtime error recovery
# ---------------------------------------------------------------------------


class TestRuntimeErrorRecovery:
    """P2: runtime.py loop continues after bad message; doesn't crash."""

    @pytest.mark.asyncio
    async def test_runtime_continues_after_decode_error(self) -> None:
        """Bad JSON message → logged and skipped; EOF → clean exit."""
        from sandbox_runtime.runtime import run

        bad_line = b"this is not json at all\n"

        mock_reader = AsyncMock()
        mock_reader.readline = AsyncMock(side_effect=[bad_line, b""])  # EOF terminates

        mock_writer = AsyncMock()
        mock_writer.write = Mock()
        mock_writer.drain = AsyncMock()

        await run(mock_reader, mock_writer)  # must not raise

    @pytest.mark.asyncio
    async def test_runtime_handles_unknown_message_type(self) -> None:
        """Unknown message type is skipped gracefully."""
        from sandbox_runtime.runtime import run

        unknown = json.dumps({"type": "UNKNOWN_TYPE_XYZ"}).encode() + b"\n"

        mock_reader = AsyncMock()
        mock_reader.readline = AsyncMock(side_effect=[unknown, b""])

        mock_writer = AsyncMock()
        mock_writer.write = Mock()
        mock_writer.drain = AsyncMock()

        await run(mock_reader, mock_writer)  # must not raise


# ---------------------------------------------------------------------------
# Pulse cleanup
# ---------------------------------------------------------------------------


class TestPulseCleanup:
    """Pulse cleanup: keep/stop/dry-run/session-filter."""

    def test_pulse_check_keeps_active_containers(self) -> None:
        """Container matched by active agent → action='keep'."""
        from pulse_cleanup import pulse_check

        containers = [{"name": "ptc-coder-aaa11111", "labels": "ptc.session_id=sess-1"}]

        with (
            patch("pulse_cleanup.get_ptc_containers", return_value=containers),
            patch("pulse_cleanup.get_active_agents_from_teams", return_value={"coder"}),
            patch("pulse_cleanup.check_container_has_active_agent", return_value=True),
        ):
            actions = pulse_check()

        assert len(actions) == 1
        assert actions[0]["action"] == "keep"

    def test_pulse_check_stops_orphaned_containers(self) -> None:
        """Container with no active agents → action='stop' and docker rm called."""
        from pulse_cleanup import pulse_check

        containers = [{"name": "ptc-orphan-00000001", "labels": "ptc.session_id=sess-old"}]

        with (
            patch("pulse_cleanup.get_ptc_containers", return_value=containers),
            patch("pulse_cleanup.get_active_agents_from_teams", return_value=set()),
            patch("pulse_cleanup.check_container_has_active_agent", return_value=False),
            patch("pulse_cleanup.subprocess.run") as mock_run,
        ):
            mock_run.return_value = MagicMock(returncode=0)
            actions = pulse_check()

        assert actions[0]["action"] == "stop"
        # docker rm -f should have been called
        rm_calls = [c for c in mock_run.call_args_list if "rm" in str(c)]
        assert len(rm_calls) >= 1

    def test_pulse_check_dry_run_does_not_call_docker_rm(self) -> None:
        """dry_run=True marks 'stop' but skips docker rm -f."""
        from pulse_cleanup import pulse_check

        containers = [{"name": "ptc-orphan-00000002", "labels": "ptc.session_id=sess-old"}]

        with (
            patch("pulse_cleanup.get_ptc_containers", return_value=containers),
            patch("pulse_cleanup.get_active_agents_from_teams", return_value=set()),
            patch("pulse_cleanup.check_container_has_active_agent", return_value=False),
            patch("pulse_cleanup.subprocess.run") as mock_docker,
        ):
            actions = pulse_check(dry_run=True)

        assert actions[0]["action"] == "stop"
        # No "rm" subprocess call
        for c in mock_docker.call_args_list:
            args_flat = list(c.args[0]) if c.args else []
            assert "rm" not in args_flat, "dry_run must not call docker rm"

    def test_pulse_check_session_filter_skips_other_sessions(self) -> None:
        """--session filters: other-session containers get action='skip'."""
        from pulse_cleanup import pulse_check

        containers = [
            {"name": "ptc-coder-mine1111", "labels": "ptc.session_id=sess-mine"},
            {"name": "ptc-coder-other222", "labels": "ptc.session_id=sess-other"},
        ]

        with (
            patch("pulse_cleanup.get_ptc_containers", return_value=containers),
            patch("pulse_cleanup.get_active_agents_from_teams", return_value=set()),
            patch("pulse_cleanup.check_container_has_active_agent", return_value=False),
            patch("pulse_cleanup.subprocess.run"),
        ):
            actions = pulse_check(session_id="sess-mine")

        by_name = {a["container"]: a["action"] for a in actions}
        assert by_name["ptc-coder-mine1111"] == "stop"   # in scope, no active agent
        assert by_name["ptc-coder-other222"] == "skip"   # filtered out


# ---------------------------------------------------------------------------
# Session ID labeling
# ---------------------------------------------------------------------------


class TestSessionIdLabeling:
    """ptc.session_id Docker label is added on container create."""

    @pytest.mark.asyncio
    async def test_create_container_adds_session_label(self) -> None:
        """docker run command includes --label ptc.session_id=<value>."""
        cm = _make_cm()
        captured: list[tuple] = []

        async def capture_exec(*args: str, **_kwargs: object) -> AsyncMock:
            captured.append(args)
            return _make_proc(returncode=0)

        with (
            patch("asyncio.create_subprocess_exec", side_effect=capture_exec),
            patch("pathlib.Path.mkdir"),
            patch("pathlib.Path.exists", return_value=False),
        ):
            await cm._create_container("tester")

        assert captured, "docker run subprocess was not called"
        cmd = list(captured[0])
        cmd_str = " ".join(cmd)
        assert "ptc.session_id" in cmd_str

    @pytest.mark.asyncio
    async def test_session_label_uses_session_file_content(self) -> None:
        """The label value matches the content of ~/.claude/.ptc-session-id."""
        cm = _make_cm()
        session_id = "my-session-abc999"
        captured: list[tuple] = []

        async def capture_exec(*args: str, **_kwargs: object) -> AsyncMock:
            captured.append(args)
            return _make_proc(returncode=0)

        with (
            patch("asyncio.create_subprocess_exec", side_effect=capture_exec),
            patch("pathlib.Path.mkdir"),
            patch("pathlib.Path.exists", return_value=True),
            patch("pathlib.Path.read_text", return_value=session_id),
        ):
            await cm._create_container("tester")

        cmd_str = " ".join(captured[0])
        assert session_id in cmd_str


# ---------------------------------------------------------------------------
# Test A — Max REPLs per container enforcement
# ---------------------------------------------------------------------------


class TestMaxReplsPerContainer:
    """_start_repl_in_container raises RuntimeError when container is at max_repls."""

    @pytest.mark.asyncio
    async def test_start_repl_raises_when_at_max_repls(self) -> None:
        """Container already at max_repls → RuntimeError with container name."""
        cm = _make_cm()
        container = _make_container()
        container.max_repls = 2

        # Fill the container to its max
        for i in range(2):
            container.repls[f"agent-{i}"] = _make_repl(f"agent-{i}", i)
        cm._containers[container.container_name] = container

        with pytest.raises(RuntimeError, match="at max REPLs"):
            await cm._start_repl_in_container(container, "overflow-agent")

    @pytest.mark.asyncio
    async def test_start_repl_raises_message_includes_limit(self) -> None:
        """Error message includes the numeric limit."""
        cm = _make_cm()
        container = _make_container()
        container.max_repls = 3

        for i in range(3):
            container.repls[f"agent-{i}"] = _make_repl(f"agent-{i}", i)
        cm._containers[container.container_name] = container

        with pytest.raises(RuntimeError) as exc:
            await cm._start_repl_in_container(container, "overflow-agent")

        assert "3" in str(exc.value)

    @pytest.mark.asyncio
    async def test_start_repl_succeeds_below_max_repls(self) -> None:
        """Below max_repls → REPL created successfully."""
        cm = _make_cm()
        container = _make_container()
        container.max_repls = 4
        cm._containers[container.container_name] = container

        # Only 1 REPL, well below limit of 4
        container.repls["existing"] = _make_repl("existing", 0)

        mock_ipc = AsyncMock()
        mock_ipc.start = AsyncMock()
        mock_ipc.stop = AsyncMock()

        with (
            patch("container_manager.IpcHost", return_value=mock_ipc),
            patch("asyncio.create_subprocess_exec", return_value=_make_proc()),
            patch.object(cm, "_wait_for_repl_ready", AsyncMock()),
        ):
            repl = await cm._start_repl_in_container(container, "new-agent")

        assert repl.agent_id == "new-agent"


# ---------------------------------------------------------------------------
# Test B — Output truncation notice
# ---------------------------------------------------------------------------


class TestCapOutput:
    """_cap_output() truncates and appends a notice when output exceeds max_bytes."""

    def test_short_output_returned_unchanged(self) -> None:
        """Output within limit is returned as-is."""
        from server import _cap_output

        text = "hello world"
        assert _cap_output(text, 100) == text

    def test_exact_limit_returned_unchanged(self) -> None:
        """Output exactly at limit is returned as-is (no truncation)."""
        from server import _cap_output

        text = "x" * 50
        assert _cap_output(text, 50) == text

    def test_over_limit_truncated_with_notice(self) -> None:
        """Output over limit is truncated and gets a notice appended."""
        from server import _cap_output

        text = "a" * 200
        result = _cap_output(text, 100)

        # Must start with the first 100 chars
        assert result.startswith("a" * 100)
        # Must contain truncation notice
        assert "truncated" in result
        assert "200" in result  # total size mentioned
        assert "100" in result  # shown size mentioned

    def test_notice_format(self) -> None:
        """Notice follows the exact format: ... [truncated: N bytes total, showing first M]."""
        from server import _cap_output

        text = "b" * 300
        result = _cap_output(text, 150)
        expected_notice = "\n... [truncated: 300 bytes total, showing first 150]"
        assert result.endswith(expected_notice)


# ---------------------------------------------------------------------------
# Test C — get_pending_responses retrieval
# ---------------------------------------------------------------------------


class TestGetPendingResponses:
    """get_pending_responses() returns accumulated pending responses and clears them."""

    def test_returns_pending_and_clears(self) -> None:
        """Pending responses are returned; internal dict is cleared afterward."""
        ipc = IpcHost(socket_path="/tmp/test-pending-a.sock", event_logger=_mock_event_logger())
        ipc._pending_responses["e-1"] = {"type": "complete", "exec_id": "e-1", "stdout": "a"}
        ipc._pending_responses["e-2"] = {"type": "complete", "exec_id": "e-2", "stdout": "b"}

        result = ipc.get_pending_responses()

        assert "e-1" in result
        assert "e-2" in result
        assert result["e-1"]["stdout"] == "a"
        assert result["e-2"]["stdout"] == "b"
        # Internal state cleared
        assert len(ipc._pending_responses) == 0

    def test_empty_pending_returns_empty_dict(self) -> None:
        """No pending responses → empty dict returned."""
        ipc = IpcHost(socket_path="/tmp/test-pending-b.sock", event_logger=_mock_event_logger())

        result = ipc.get_pending_responses()

        assert result == {}
        assert len(ipc._pending_responses) == 0

    def test_returned_dict_is_a_copy(self) -> None:
        """Returned dict is independent of internal state (copy, not reference)."""
        ipc = IpcHost(socket_path="/tmp/test-pending-c.sock", event_logger=_mock_event_logger())
        ipc._pending_responses["e-x"] = {"type": "complete", "exec_id": "e-x", "stdout": "val"}

        result = ipc.get_pending_responses()

        # Mutating the returned dict must not affect IpcHost internal state
        result["e-new"] = {"type": "error"}
        assert "e-new" not in ipc._pending_responses

    def test_second_call_returns_empty(self) -> None:
        """After one retrieval, second call returns empty dict (cleared on first)."""
        ipc = IpcHost(socket_path="/tmp/test-pending-d.sock", event_logger=_mock_event_logger())
        ipc._pending_responses["e-once"] = {"type": "complete", "exec_id": "e-once", "stdout": "z"}

        first = ipc.get_pending_responses()
        second = ipc.get_pending_responses()

        assert len(first) == 1
        assert len(second) == 0

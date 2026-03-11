"""PTC event logger — structured JSONL for all sandbox events."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

LOG_FILE = Path.home() / ".claude" / "logs" / "ptc-events.jsonl"


class PtcEventLogger:
    """Append-only JSONL logger for all PTC observability events.

    Each event has an envelope: {ts, event, agent_id, exec_id, container, data}.
    Empty string fields are omitted for compactness.
    """

    def __init__(self, log_path: Path = LOG_FILE) -> None:
        self.log_path = log_path
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def _emit(
        self,
        event: str,
        agent_id: str = "",
        exec_id: str = "",
        container: str = "",
        data: dict | None = None,
    ) -> None:
        """Write a single JSONL event line."""
        entry: dict = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "event": event,
            "agent_id": agent_id,
            "exec_id": exec_id,
            "container": container,
            "data": data or {},
        }
        # Remove empty string fields for compactness
        entry = {k: v for k, v in entry.items() if v != ""}
        with open(self.log_path, "a") as f:
            f.write(json.dumps(entry, separators=(",", ":")) + "\n")

    # -------------------------------------------------------------------
    # Container lifecycle (6 methods)
    # -------------------------------------------------------------------

    def log_container_create(
        self,
        agent_id: str,
        container: str,
        role: str,
        image: str,
        memory_mb: int,
    ) -> None:
        self._emit(
            "container_create",
            agent_id=agent_id,
            container=container,
            data={"role": role, "image": image, "memory_mb": memory_mb},
        )

    def log_container_ready(
        self,
        agent_id: str,
        container: str,
        startup_ms: int,
        pip_install_ms: int,
        packages_installed: int,
    ) -> None:
        self._emit(
            "container_ready",
            agent_id=agent_id,
            container=container,
            data={
                "startup_ms": startup_ms,
                "pip_install_ms": pip_install_ms,
                "packages_installed": packages_installed,
            },
        )

    def log_container_stop(
        self,
        agent_id: str,
        container: str,
        reason: str,
        uptime_s: int,
        total_executions: int,
    ) -> None:
        self._emit(
            "container_stop",
            agent_id=agent_id,
            container=container,
            data={
                "reason": reason,
                "uptime_s": uptime_s,
                "total_executions": total_executions,
            },
        )

    def log_container_crash(
        self,
        agent_id: str,
        container: str,
        reason: str,
        memory_at_crash_mb: int,
        active_repls: int,
    ) -> None:
        self._emit(
            "container_crash",
            agent_id=agent_id,
            container=container,
            data={
                "reason": reason,
                "memory_at_crash_mb": memory_at_crash_mb,
                "active_repls": active_repls,
            },
        )

    def log_container_health(
        self,
        agent_id: str,
        container: str,
        ping_latency_ms: int,
        memory_mb: int,
        cpu_pct: float,
        repl_count: int,
    ) -> None:
        self._emit(
            "container_health",
            agent_id=agent_id,
            container=container,
            data={
                "ping_latency_ms": ping_latency_ms,
                "memory_mb": memory_mb,
                "cpu_pct": cpu_pct,
                "repl_count": repl_count,
            },
        )

    def log_container_handoff(
        self,
        container: str,
        old_agent_id: str,
        new_agent_id: str,
        namespace_reset: bool,
    ) -> None:
        self._emit(
            "container_handoff",
            container=container,
            data={
                "old_agent_id": old_agent_id,
                "new_agent_id": new_agent_id,
                "namespace_reset": namespace_reset,
            },
        )

    # -------------------------------------------------------------------
    # REPL pool (3 methods)
    # -------------------------------------------------------------------

    def log_repl_start(
        self,
        agent_id: str,
        container: str,
        repl_index: int,
        parent_agent_id: str | None,
        is_sub_agent: bool,
    ) -> None:
        self._emit(
            "repl_start",
            agent_id=agent_id,
            container=container,
            data={
                "repl_index": repl_index,
                "parent_agent_id": parent_agent_id,
                "is_sub_agent": is_sub_agent,
            },
        )

    def log_repl_stop(
        self,
        agent_id: str,
        container: str,
        repl_index: int,
        reason: str,
        exec_count: int,
        uptime_s: int,
    ) -> None:
        self._emit(
            "repl_stop",
            agent_id=agent_id,
            container=container,
            data={
                "repl_index": repl_index,
                "reason": reason,
                "exec_count": exec_count,
                "uptime_s": uptime_s,
            },
        )

    def log_repl_crash(
        self,
        agent_id: str,
        container: str,
        repl_index: int,
        reason: str,
        other_repls_affected: bool,
    ) -> None:
        self._emit(
            "repl_crash",
            agent_id=agent_id,
            container=container,
            data={
                "repl_index": repl_index,
                "reason": reason,
                "other_repls_affected": other_repls_affected,
            },
        )

    # -------------------------------------------------------------------
    # Code execution (4 methods)
    # -------------------------------------------------------------------

    def log_exec_start(
        self,
        agent_id: str,
        exec_id: str,
        code_length: int,
        has_await: bool,
    ) -> None:
        self._emit(
            "exec_start",
            agent_id=agent_id,
            exec_id=exec_id,
            data={"code_length": code_length, "has_await": has_await},
        )

    def log_exec_complete(
        self,
        agent_id: str,
        exec_id: str,
        duration_ms: int,
        stdout_bytes: int,
        tool_calls: int,
        namespace_keys: list[str],
        namespace_size_kb: int,
    ) -> None:
        self._emit(
            "exec_complete",
            agent_id=agent_id,
            exec_id=exec_id,
            data={
                "duration_ms": duration_ms,
                "stdout_bytes": stdout_bytes,
                "tool_calls": tool_calls,
                "namespace_keys": namespace_keys,
                "namespace_size_kb": namespace_size_kb,
            },
        )

    def log_exec_error(
        self,
        agent_id: str,
        exec_id: str,
        error: str,
        traceback_preview: str,
        duration_ms: int,
    ) -> None:
        self._emit(
            "exec_error",
            agent_id=agent_id,
            exec_id=exec_id,
            data={
                "error": error,
                "traceback_preview": traceback_preview,
                "duration_ms": duration_ms,
            },
        )

    def log_exec_timeout(
        self,
        agent_id: str,
        exec_id: str,
        timeout_seconds: int,
        tool_calls_before_timeout: int,
    ) -> None:
        self._emit(
            "exec_timeout",
            agent_id=agent_id,
            exec_id=exec_id,
            data={
                "timeout_seconds": timeout_seconds,
                "tool_calls_before_timeout": tool_calls_before_timeout,
            },
        )

    # -------------------------------------------------------------------
    # IPC health (3 methods)
    # -------------------------------------------------------------------

    def log_ipc_connect(
        self,
        agent_id: str,
        socket_path: str,
    ) -> None:
        self._emit(
            "ipc_connect",
            agent_id=agent_id,
            data={"socket_path": socket_path},
        )

    def log_ipc_disconnect(
        self,
        agent_id: str,
        reason: str,
        pending_calls: int,
    ) -> None:
        self._emit(
            "ipc_disconnect",
            agent_id=agent_id,
            data={"reason": reason, "pending_calls": pending_calls},
        )

    def log_ipc_ping(
        self,
        agent_id: str,
        latency_ms: int,
    ) -> None:
        self._emit(
            "ipc_ping",
            agent_id=agent_id,
            data={"latency_ms": latency_ms},
        )

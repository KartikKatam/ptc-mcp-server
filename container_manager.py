"""Persistent container lifecycle management with REPL pool and IPC."""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ipc_host import IpcHost  # type: ignore[import-not-found]

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------
@dataclass
class ReplHandle:
    """One Python REPL process inside a container."""

    agent_id: str
    repl_index: int
    ipc: Any  # IpcHost instance
    started_at: datetime
    exec_count: int = 0


@dataclass
class ContainerInfo:
    """One Docker container, potentially hosting multiple REPLs."""

    container_name: str
    role: str
    created_at: datetime
    last_used_at: datetime
    repls: dict[str, ReplHandle] = field(default_factory=dict)
    max_repls: int = 6


# ---------------------------------------------------------------------------
# Container Manager
# ---------------------------------------------------------------------------
class ContainerManager:
    """Manages persistent Docker containers with REPL pool."""

    def __init__(
        self,
        config: dict,
        project_root: str,
        event_logger: Any,
    ) -> None:
        self._config = config
        self._project_root = project_root
        self._logger = event_logger
        self._containers: dict[str, ContainerInfo] = {}
        self._agent_to_container: dict[str, str] = {}
        self._parent_map: dict[str, str] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self.docker_available: bool = False
        self._repl_counter: int = 0

    # -------------------------------------------------------------------
    # Public API
    # -------------------------------------------------------------------

    async def get_or_create_repl(self, agent_id: str, role: str) -> ReplHandle:
        """Route agent to the right container and REPL."""
        # 1. Existing REPL?
        if agent_id in self._agent_to_container:
            container_name = self._agent_to_container[agent_id]
            container = self._containers[container_name]
            return container.repls[agent_id]

        # 2. Sub-agent? Use parent's container
        parent_id = self._parent_map.get(agent_id)
        if parent_id and parent_id in self._agent_to_container:
            container_name = self._agent_to_container[parent_id]
            container = self._containers[container_name]
            if len(container.repls) < container.max_repls:
                return await self._start_repl_in_container(container, agent_id)

        # 3. Idle same-role container?
        for container in self._containers.values():
            if container.role == role and len(container.repls) == 0:
                return await self._start_repl_in_container(container, agent_id)

        # 4. Create new container + REPL
        # Check container limit before creating new one
        max_containers = self._config.get("resource_limits", {}).get("max_containers", 20)
        if len(self._containers) >= max_containers:
            raise RuntimeError(
                f"Container limit reached ({max_containers}). "
                "Stop unused containers with ptc_shutdown or ptc_shutdown_all."
            )
        container = await self._create_container(role)
        return await self._start_repl_in_container(container, agent_id)

    async def register_parent(self, sub_agent_id: str, parent_agent_id: str) -> None:
        """Register a sub-agent's parent for container routing."""
        self._parent_map[sub_agent_id] = parent_agent_id

    async def execute_code(self, agent_id: str, code: str, timeout: int) -> dict:
        """Execute code in agent's REPL via IPC, with per-agent lock."""
        if agent_id not in self._locks:
            self._locks[agent_id] = asyncio.Lock()

        async with self._locks[agent_id]:
            container_name = self._agent_to_container[agent_id]
            container = self._containers[container_name]
            repl = container.repls[agent_id]
            exec_id = f"e-{uuid.uuid4().hex[:12]}"
            result = await repl.ipc.send_execute(exec_id, code, timeout)
            repl.exec_count += 1
            container.last_used_at = datetime.now(timezone.utc)
            return result

    async def execute_code_with_recovery(
        self, agent_id: str, code: str, timeout: int
    ) -> dict:
        """Execute code with crash recovery — health check first, restart if stale."""
        container_name = self._agent_to_container.get(agent_id)
        if not container_name:
            raise RuntimeError(f"No container for agent {agent_id}")

        container = self._containers[container_name]
        repl = container.repls.get(agent_id)
        if not repl:
            raise RuntimeError(f"No REPL for agent {agent_id}")

        # Health check before execution
        healthy = await repl.ipc.health_check(timeout=2.0)
        if not healthy:
            logger.warning(
                "REPL %d for %s unhealthy, restarting", repl.repl_index, agent_id
            )
            # Stop old REPL and start fresh one
            await self.stop_repl(agent_id)
            new_repl = await self._start_repl_in_container(container, agent_id)
            repl = new_repl  # noqa: F841

            # Execute code in fresh REPL
            result = await self.execute_code(agent_id, code, timeout)

            # Prepend namespace-lost warning so the agent knows
            if result.get("type") == "complete":
                warning = (
                    "⚠ REPL RESTARTED: Your persistent namespace was lost. "
                    "Variables from previous ptc_execute calls are no longer available. "
                    "You may need to re-import modules and re-load data.\n\n"
                )
                result["stdout"] = warning + result.get("stdout", "")
            return result

        return await self.execute_code(agent_id, code, timeout)

    async def health_check(self, agent_id: str) -> dict:
        """Ping agent's REPL."""
        container_name = self._agent_to_container[agent_id]
        container = self._containers[container_name]
        repl = container.repls[agent_id]
        healthy = await repl.ipc.health_check()
        return {"healthy": healthy, "agent_id": agent_id}

    async def stop_container(self, container_name: str) -> None:
        """Stop container and all its REPLs."""
        container = self._containers.get(container_name)
        if container:
            # Stop all IPC hosts
            for agent_id, repl in container.repls.items():
                await repl.ipc.stop()
                self._agent_to_container.pop(agent_id, None)
                self._locks.pop(agent_id, None)

        # docker rm -f
        proc = await asyncio.create_subprocess_exec(
            "docker",
            "rm",
            "-f",
            container_name,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        await proc.wait()

        self._containers.pop(container_name, None)
        logger.info("Stopped container %s", container_name)

    async def stop_all(self) -> None:
        """Stop all containers."""
        names = list(self._containers.keys())
        for name in names:
            await self.stop_container(name)

    async def reset_namespace(self, agent_id: str) -> dict:
        """Clear persistent namespace in agent's REPL, preserving builtins."""
        return await self.execute_code(
            agent_id,
            "_ptc_builtins = __builtins__; globals().clear(); __builtins__ = _ptc_builtins; del _ptc_builtins; print('namespace reset')",
            10,
        )

    # -------------------------------------------------------------------
    # Internal methods
    # -------------------------------------------------------------------

    def _build_mount_args(self) -> list[str]:
        """Build Docker -v args from config. Default: project_root → /workspace:rw."""
        mount_cfg = self._config.get("mounts", {})
        mode = mount_cfg.get("mode", "project_root")
        args: list[str] = []
        if mode == "custom" and mount_cfg.get("custom"):
            for m in mount_cfg["custom"]:
                args.extend(["-v", f"{m['host']}:{m['container']}:{m.get('access', 'rw')}"])
        else:
            args.extend(["-v", f"{self._project_root}:/workspace:rw"])
        return args

    def _build_pythonpath(self) -> str:
        """Build PYTHONPATH from rw mount container paths + /ptc_server."""
        mount_cfg = self._config.get("mounts", {})
        paths = []
        if mount_cfg.get("mode") == "custom" and mount_cfg.get("custom"):
            for m in mount_cfg["custom"]:
                if m.get("access", "rw") == "rw":
                    paths.append(m["container"])
        if not paths:
            paths.append("/workspace")
        paths.append("/ptc_server")
        return ":".join(paths)

    async def _create_container(self, role: str) -> ContainerInfo:
        """Create Docker container with base image."""
        config = self._config
        limits = config["resource_limits"]
        docker_cfg = config["docker"]
        ipc_cfg = config["ipc"]

        container_name = (
            f"{docker_cfg['container_prefix']}-{role}-{uuid.uuid4().hex[:8]}"
        )
        socket_dir = f"{ipc_cfg['socket_dir']}/{container_name}"
        Path(socket_dir).mkdir(parents=True, exist_ok=True)

        image = f"ptc-{role}:latest"
        server_dir = str(Path(__file__).parent)
        runtime_dir = str(Path(__file__).parent / "sandbox_runtime")

        session_id = "unknown"
        session_file = Path.home() / ".claude" / ".ptc-session-id"
        if session_file.exists():
            session_id = session_file.read_text().strip()

        cmd = [
            "docker",
            "run",
            "-d",
            "--name",
            container_name,
            "--network",
            "bridge",
            "--memory",
            f"{limits['memory_mb']}m",
            "--cpus",
            str(limits["cpu_cores"]),
            "--tmpfs",
            f"/tmp:size={limits.get('disk_mb', 256)}m",
            "--label", f"ptc.session_id={session_id}",
            *self._build_mount_args(),
            "-v",
            f"{socket_dir}:/ptc_ipc",
            "-v",
            f"{runtime_dir}:/ptc_runtime:ro",
            "-v",
            f"{server_dir}:/ptc_server:ro",
            "-e",
            f"PYTHONPATH={self._build_pythonpath()}",
            image,
            "sleep",
            "infinity",
        ]

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr_data = await proc.communicate()

        if proc.returncode != 0:
            error_msg = stderr_data.decode() if stderr_data else "Unknown error"
            raise RuntimeError(
                f"Failed to create container {container_name}: {error_msg}"
            )

        now = datetime.now(timezone.utc)
        container = ContainerInfo(
            container_name=container_name,
            role=role,
            created_at=now,
            last_used_at=now,
        )
        self._containers[container_name] = container

        self._logger.log_container_create(
            "", container_name, role, image, limits["memory_mb"]
        )
        logger.info("Created container %s for role %s", container_name, role)

        return container

    async def stop_repl(self, agent_id: str) -> None:
        """Kill specific REPL, remove from tracking. Container stays alive."""
        container_name = self._agent_to_container.get(agent_id)
        if not container_name:
            return
        container = self._containers.get(container_name)
        if not container:
            return
        repl = container.repls.get(agent_id)
        if not repl:
            return

        # Stop IPC host
        await repl.ipc.stop()

        # Kill REPL process inside container
        proc = await asyncio.create_subprocess_exec(
            "docker",
            "exec",
            container.container_name,
            "pkill",
            "-f",
            f"repl-{repl.repl_index}.sock",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        await proc.wait()

        # Remove from tracking
        del container.repls[agent_id]
        self._agent_to_container.pop(agent_id, None)
        self._locks.pop(agent_id, None)

        logger.info(
            "Stopped REPL %d for %s in %s", repl.repl_index, agent_id, container_name
        )

    async def handle_handoff(self, old_agent_id: str, new_agent_id: str) -> ReplHandle:
        """Hand off old agent's container to new agent.

        Kills old REPL, starts fresh REPL for new agent in same container.
        Container persists — no pip reinstall needed.
        """
        container_name = self._agent_to_container[old_agent_id]
        container = self._containers[container_name]

        # Kill old REPL
        await self.stop_repl(old_agent_id)

        # Start fresh REPL for new agent
        repl = await self._start_repl_in_container(container, new_agent_id)

        # Log handoff event
        self._logger.log_container_handoff(container_name, old_agent_id, new_agent_id, True)
        logger.info(
            "Handoff from %s to %s in %s", old_agent_id, new_agent_id, container_name
        )

        return repl

    async def cleanup_idle_containers(self, idle_timeout_seconds: int = 300) -> None:
        """Destroy containers that have been idle longer than the timeout."""
        now = datetime.now(timezone.utc)
        to_remove = []
        for name, container in self._containers.items():
            if len(container.repls) == 0:
                idle_secs = (now - container.last_used_at).total_seconds()
                if idle_secs > idle_timeout_seconds:
                    to_remove.append(name)
                    logger.info(
                        "Idle container %s (%.0fs idle) scheduled for cleanup",
                        name,
                        idle_secs,
                    )

        for name in to_remove:
            await self.stop_container(name)

    def get_all_status(self) -> dict:
        """Return status of all containers."""
        containers = []
        for name, container in self._containers.items():
            containers.append(
                {
                    "container_name": name,
                    "role": container.role,
                    "repls": len(container.repls),
                }
            )
        return {"containers": containers}

    async def _wait_for_repl_ready(
        self, ipc: IpcHost, timeout_seconds: float
    ) -> None:
        """Poll-based readiness check for REPL startup."""
        deadline = time.monotonic() + timeout_seconds
        interval = 0.05
        while time.monotonic() < deadline:
            try:
                healthy = await ipc.health_check(timeout=0.5)
                if healthy:
                    return
            except Exception:
                pass
            await asyncio.sleep(interval)
            interval = min(interval * 1.5, 0.2)
        raise RuntimeError(f"REPL not ready within {timeout_seconds}s")

    async def _start_repl_in_container(
        self, container: ContainerInfo, agent_id: str
    ) -> ReplHandle:
        """Start a new REPL process inside an existing container."""
        # Enforce max REPLs per container
        if len(container.repls) >= container.max_repls:
            raise RuntimeError(
                f"Container {container.container_name} at max REPLs ({container.max_repls})"
            )

        repl_index = self._repl_counter
        self._repl_counter += 1
        socket_name = f"repl-{repl_index}.sock"
        ipc_cfg = self._config["ipc"]
        socket_dir = f"{ipc_cfg['socket_dir']}/{container.container_name}"
        socket_path = f"{socket_dir}/{socket_name}"

        # Create IPC host FIRST so the socket exists when the REPL connects
        ipc = IpcHost(
            socket_path=socket_path,
            event_logger=self._logger,
        )
        await ipc.start()

        try:
            # Start REPL process in container (connects to the socket we just created)
            cmd = [
                "docker", "exec", "-d",
                container.container_name,
                "python3", "/ptc_runtime/runtime.py",
                "--socket", socket_name,
            ]

            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await proc.wait()

            # Wait for REPL to connect and respond
            repl_timeout = self._config.get("repl_pool", {}).get(
                "repl_start_timeout_seconds", 5
            )
            await self._wait_for_repl_ready(ipc, repl_timeout)
        except Exception:
            # Clean up on failure
            await ipc.stop()
            logger.error("Failed to start REPL for %s in %s", agent_id, container.container_name)
            raise

        now = datetime.now(timezone.utc)
        repl = ReplHandle(
            agent_id=agent_id,
            repl_index=repl_index,
            ipc=ipc,
            started_at=now,
        )

        container.repls[agent_id] = repl
        container.last_used_at = now
        self._agent_to_container[agent_id] = container.container_name

        self._logger.log_repl_start(
            agent_id, container.container_name, repl_index, None, False
        )
        logger.info(
            "Started REPL %d for %s in %s",
            repl_index,
            agent_id,
            container.container_name,
        )

        return repl

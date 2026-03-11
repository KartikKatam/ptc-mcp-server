#!/usr/bin/env python3
"""PTC Sandbox MCP Server — single ptc_execute tool with observability.

Replaces the 15-tool architecture with a single ptc_execute tool backed by
persistent Docker containers, IPC over Unix sockets, and REPL pools.

Registration:
    claude mcp add local-ptc -- python ~/.claude/mcp/ptc-server/server.py
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import subprocess
import sys
from pathlib import Path

from mcp.server.fastmcp import FastMCP

# Add server directory to path for local imports
SERVER_DIR = Path(__file__).parent
sys.path.insert(0, str(SERVER_DIR))

from container_manager import ContainerManager  # noqa: E402
from event_logger import PtcEventLogger  # noqa: E402
from pulse_cleanup import pulse_check  # noqa: E402

logging.basicConfig(level=logging.INFO, stream=sys.stderr)
logger = logging.getLogger("ptc-server")

CONFIG_FILE = SERVER_DIR / "config.json"

with open(CONFIG_FILE) as _f:
    config = json.load(_f)


def _detect_project_root() -> str:
    """Detect project root via git or fall back to cwd."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass
    return str(Path.cwd())


def _check_docker() -> bool:
    """Check if Docker is available."""
    try:
        result = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            timeout=5,
        )
        return result.returncode == 0
    except Exception:
        return False


def _cap_output(output: str, max_bytes: int) -> str:
    """Truncate output to max_bytes with truncation notice if exceeded."""
    if len(output) <= max_bytes:
        return output
    truncated = output[:max_bytes]
    notice = f"\n... [truncated: {len(output)} bytes total, showing first {max_bytes}]"
    return truncated + notice


PROJECT_ROOT = os.environ.get("PTC_PROJECT_ROOT") or _detect_project_root()

mcp = FastMCP("ptc-sandbox")
event_logger = PtcEventLogger()
container_manager = ContainerManager(
    config=config,
    project_root=PROJECT_ROOT,
    event_logger=event_logger,
)
container_manager.docker_available = _check_docker()

# Fallback: write .ptc-session-id if hooks haven't
_session_file = Path.home() / ".claude" / ".ptc-session-id"
if not _session_file.exists():
    _sid = os.environ.get("CLAUDE_SESSION_ID", "")
    if _sid:
        try:
            _session_file.write_text(_sid)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# MCP Tools
# ---------------------------------------------------------------------------


@mcp.tool()
async def ptc_execute(agent_id: str, role: str, code: str, timeout: int = 0) -> str:
    """Execute Python code in a persistent sandboxed container.

    The container has:
    - Persistent namespace — variables from previous calls survive
    - Rich Python packages: pandas, numpy, networkx, ast, etc.
    - /workspace mount with project files (read-write)
    - Bridge networking — direct HTTP requests via requests/urllib
    - Direct file I/O via open(), subprocess via subprocess.run()

    Only print() output returns to your context. All intermediate data stays in container.

    Args:
        agent_id: Unique agent identifier.
        role: Agent role (explorer, coder, tester, auditor, strategist, researcher).
        code: Python code to execute. Top-level await is supported.
        timeout: Optional timeout in seconds (0 = use default from config).
    """
    if not container_manager.docker_available:
        return json.dumps(
            {"error": "Docker required for PTC sandbox. Run: docker info"}
        )

    await _ensure_cleanup_started()

    effective_timeout = (
        timeout if timeout > 0 else config["resource_limits"]["timeout_seconds"]
    )

    try:
        await container_manager.get_or_create_repl(agent_id, role)
        result = await container_manager.execute_code_with_recovery(agent_id, code, effective_timeout)
    except Exception as e:
        logger.error("ptc_execute error for %s: %s", agent_id, e)
        return f"ERROR: {type(e).__name__}: {e}"

    if result.get("type") == "complete":
        output = result.get("stdout", "")
        stderr = result.get("stderr", "")
        if stderr:
            output += f"\nSTDERR: {stderr}"
        return _cap_output(output, config["resource_limits"]["max_output_bytes"])
    else:
        return _cap_output(
            f"ERROR: {result.get('message', 'unknown')}\n{result.get('traceback', '')}",
            config["resource_limits"]["max_output_bytes"],
        )


@mcp.tool()
async def ptc_status(agent_id: str = "") -> str:
    """Get PTC container status. If agent_id is empty, returns all containers."""
    if agent_id:
        info = await container_manager.health_check(agent_id)
        return json.dumps(info)
    return json.dumps(container_manager.get_all_status())


@mcp.tool()
async def ptc_reset_namespace(agent_id: str) -> str:
    """Clear persistent namespace in agent's container."""
    await container_manager.reset_namespace(agent_id)
    return json.dumps({"status": "namespace_reset", "agent_id": agent_id})


@mcp.tool()
async def ptc_shutdown(agent_id: str) -> str:
    """Shut down REPL for a specific agent."""
    await container_manager.stop_repl(agent_id)
    return json.dumps({"status": "stopped", "agent_id": agent_id})


@mcp.tool()
async def ptc_shutdown_all() -> str:
    """Shut down all PTC containers."""
    await container_manager.stop_all()
    return json.dumps({"status": "all_stopped"})


# ---------------------------------------------------------------------------
# Pulse cleanup background task
# ---------------------------------------------------------------------------

_cleanup_task: asyncio.Task | None = None  # type: ignore[type-arg]


async def _pulse_cleanup_loop() -> None:
    """Periodically check for orphaned containers using pulse check."""
    interval = 600  # 10 minutes
    while True:
        await asyncio.sleep(interval)
        try:
            loop = asyncio.get_event_loop()
            # Run pulse check in executor since it uses subprocess
            actions = await loop.run_in_executor(None, pulse_check)
            stopped = [a for a in actions if a["action"] == "stop"]
            if stopped:
                logger.info("Pulse cleanup stopped %d orphaned containers", len(stopped))
                # Also remove from in-memory tracking
                for action in stopped:
                    container_name = action["container"]
                    if container_name in container_manager._containers:
                        # Clean up internal state
                        container = container_manager._containers[container_name]
                        for agent_id in list(container.repls.keys()):
                            container_manager._agent_to_container.pop(agent_id, None)
                            container_manager._locks.pop(agent_id, None)
                        del container_manager._containers[container_name]
        except Exception as e:
            logger.error("Pulse cleanup error: %s", e)


async def _ensure_cleanup_started() -> None:
    """Start pulse cleanup loop if not already running."""
    global _cleanup_task  # noqa: PLW0603
    if _cleanup_task is None or _cleanup_task.done():
        _cleanup_task = asyncio.create_task(_pulse_cleanup_loop())


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    logger.info("PTC server starting. Docker: %s", container_manager.docker_available)
    logger.info("Project root: %s", PROJECT_ROOT)
    mcp.run(transport="stdio")

#!/usr/bin/env python3
"""PTC Sandbox MCP Server — single ptc_execute tool with observability.

Replaces the 15-tool architecture with a single ptc_execute tool backed by
persistent Docker containers, IPC over Unix sockets, and REPL pools.

Supports two transport modes:
  stdio (default): One server per Claude Code process (legacy).
  sse:             Single shared server — all agents connect to one process.
                   Enables cross-agent REPL pool sharing.

Registration (SSE — recommended):
    python ~/.claude/mcp/ptc-server/server.py --transport sse --port 8741
    claude mcp add local-ptc --transport sse http://localhost:8741/sse

Registration (stdio — legacy):
    claude mcp add local-ptc -- python ~/.claude/mcp/ptc-server/server.py
"""

from __future__ import annotations

import argparse
import asyncio
import atexit
import json
import logging
import os
import signal
import subprocess
import sys
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.server.session import ServerSession, InitializationState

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
# Monkey-patch: auto-promote sessions that reconnect without re-initializing.
#
# Claude Code's MCP client reconnects the SSE stream after a server restart
# but doesn't re-send the `initialize` request. The MCP SDK rejects all
# subsequent requests with "Received request before initialization was
# complete". This patch auto-promotes uninitialized sessions to Initialized
# state instead of raising, so reconnected clients work without a new session.
#
# Tracking: https://github.com/anthropics/claude-code/issues/30224
# ---------------------------------------------------------------------------

_original_received_request = ServerSession._received_request


async def _patched_received_request(self, request):
    """Wrap _received_request to auto-promote uninitialized sessions."""
    try:
        return await _original_received_request(self, request)
    except RuntimeError as e:
        if "before initialization was complete" in str(e):
            logger.warning(
                "Auto-promoting uninitialized session to Initialized "
                "(client reconnected without re-initializing)"
            )
            self._initialization_state = InitializationState.Initialized
            return await _original_received_request(self, request)
        raise


ServerSession._received_request = _patched_received_request  # type: ignore[method-assign]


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

    Available analysis libraries (import in your code):
      ptc_tools.repomap      — tree-sitter + PageRank codebase mapping
      ptc_tools.symbols      — symbol extraction and API surface analysis
      ptc_tools.dependencies — call graphs, import cycles, change impact
      ptc_tools.contracts    — env deps, shared state, side effect detection
      ptc_tools.research     — HTTP fetch, content extraction, API lookup, PDF, synthesis
      Run: from ptc_tools import catalog; print(catalog())

    Args:
        agent_id: Unique agent identifier.
        role: Agent role label (for logging/observability only — does not affect container selection). Use "general" for non-workflow sessions.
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
        repl = await container_manager.get_or_create_repl(agent_id, role)
        namespace_lost = repl.exec_count == -1
        if namespace_lost:
            repl.exec_count = 0  # Reset the signal
        # Also detect namespace loss from idle-reaped containers
        if agent_id in container_manager._namespace_lost_agents:
            namespace_lost = True
            container_manager._namespace_lost_agents.discard(agent_id)
        result = await container_manager.execute_code_with_recovery(agent_id, code, effective_timeout)
    except Exception as e:
        logger.error("ptc_execute error for %s: %s", agent_id, e)
        return f"ERROR: {type(e).__name__}: {e}"

    if result.get("type") == "complete":
        output = result.get("stdout", "")
        stderr = result.get("stderr", "")
        if stderr:
            output += f"\nSTDERR: {stderr}"
        if namespace_lost:
            output = (
                "⚠ REPL RESTARTED: Server was restarted. Your persistent namespace "
                "was lost — variables from previous ptc_execute calls are gone. "
                "Packages are still installed. Re-run any setup code you need.\n\n"
            ) + output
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
async def ptc_register_parent(sub_agent_id: str, parent_agent_id: str) -> str:
    """Register a sub-agent's parent so it shares the parent's container.

    Call this BEFORE the sub-agent's first ptc_execute(). The sub-agent's REPL
    will be placed in the parent's existing container (up to 6 REPLs per
    container), sharing installed packages but with an isolated namespace.

    Args:
        sub_agent_id: The agent_id the sub-agent will use in ptc_execute().
        parent_agent_id: The agent_id of the parent (must already have a container).
    """
    await container_manager.register_parent(sub_agent_id, parent_agent_id)
    return json.dumps({
        "status": "registered",
        "sub_agent_id": sub_agent_id,
        "parent_agent_id": parent_agent_id,
    })


@mcp.tool()
async def ptc_shutdown_all() -> str:
    """Shut down all PTC containers."""
    await container_manager.stop_all()
    return json.dumps({"status": "all_stopped"})


# ---------------------------------------------------------------------------
# Health endpoint — used by daemon for readiness probing
# ---------------------------------------------------------------------------

from starlette.requests import Request
from starlette.responses import JSONResponse


@mcp.custom_route("/health", methods=["GET"])
async def health_check(request: Request) -> JSONResponse:
    """Health endpoint for daemon readiness probing.

    Returns 200 with server status. The daemon polls this instead of doing
    a raw TCP probe, ensuring the MCP protocol stack is fully initialized.
    """
    return JSONResponse({
        "status": "ok",
        "version": "ptc-sandbox",
        "docker": container_manager.docker_available,
        "containers": len(container_manager._containers),
    })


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
# Lifecycle: signal handling + orphan cleanup
# ---------------------------------------------------------------------------


def _recover_or_cleanup() -> None:
    """Recover state from a previous server instance, or clean up orphans.

    Tries to reconnect to surviving Docker containers from a crashed server.
    Containers that survived keep their installed packages — only the REPL
    processes need to be restarted (happens on first ptc_execute call).
    Containers not found in the state file are treated as orphans and removed.
    """
    recovered = container_manager.recover_state()
    if recovered:
        logger.info("Recovered %d container(s) from previous server", recovered)
    else:
        logger.info("No containers to recover")


_cleanup_done = False


def _cleanup_containers_sync() -> None:
    """Stop all ptc-* containers via subprocess (no asyncio required).

    Called from both the signal handler and atexit. Uses a flag to
    prevent double cleanup.
    """
    global _cleanup_done  # noqa: PLW0603
    if _cleanup_done:
        return
    _cleanup_done = True

    logger.info("Cleanup: stopping all ptc-* containers")
    try:
        result = subprocess.run(
            ["docker", "ps", "-q", "--filter", "name=ptc-"],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode != 0 or not result.stdout.strip():
            logger.info("Cleanup: no containers to clean up")
            return

        container_ids = result.stdout.strip().split("\n")
        logger.info("Cleanup: removing %d container(s)", len(container_ids))
        subprocess.run(
            ["docker", "rm", "-f", *container_ids],
            capture_output=True, timeout=30,
        )
        # Clear state file so restart doesn't try to recover dead containers
        try:
            container_manager.STATE_FILE.unlink(missing_ok=True)
        except Exception:
            pass
        logger.info("Cleanup: done")
    except Exception as e:
        logger.error("Cleanup: container cleanup failed: %s", e)


def _shutdown_signal_handler(signum: int, _frame: object) -> None:
    """Handle SIGTERM/SIGINT: clean up containers synchronously, then exit."""
    sig_name = signal.Signals(signum).name
    logger.info("Received %s — cleaning up containers", sig_name)
    _cleanup_containers_sync()
    sys.exit(0)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PTC Sandbox MCP Server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "sse"],
        default="stdio",
        help="Transport mode (default: stdio)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8741,
        help="Port for SSE transport (default: 8741)",
    )
    args = parser.parse_args()

    # Register cleanup for both signal-based and normal exits.
    # Signal handler catches SIGTERM/SIGINT (default Python handler doesn't
    # run atexit). atexit catches normal sys.exit() from uvicorn shutdown.
    # The _cleanup_done flag prevents double cleanup.
    if container_manager.docker_available:
        signal.signal(signal.SIGTERM, _shutdown_signal_handler)
        signal.signal(signal.SIGINT, _shutdown_signal_handler)
        atexit.register(_cleanup_containers_sync)

    # Recover containers from previous crashed server, or clean up orphans
    if container_manager.docker_available:
        _recover_or_cleanup()

    logger.info(
        "PTC server starting. Transport: %s, Docker: %s",
        args.transport,
        container_manager.docker_available,
    )
    logger.info("Project root: %s", PROJECT_ROOT)

    if args.transport == "sse":
        logger.info("SSE mode on port %d — all agents share this process", args.port)
        mcp.settings.port = args.port
    mcp.run(transport=args.transport)

#!/usr/bin/env python3
"""MCP server exposing PTC (Programmatic Tool Calling) via a single tool.

Wraps ptc_wrapper.py execution logic as an MCP tool:
  - ptc_execute: Run Python code in a persistent namespace
"""
from __future__ import annotations

import sys
from pathlib import Path

# Ensure scripts/ is importable
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcp.server.fastmcp import FastMCP

import ptc_wrapper

mcp = FastMCP("local-ptc")


@mcp.tool()
def ptc_execute(code: str, agent_id: str = "benchmark-ptc", role: str = "explorer") -> str:  # noqa: ARG001
    """Execute Python code in a persistent namespace with async tool functions.

    Available async functions in the namespace:
      - await read_file(path="...") — read a file from the workspace
      - await list_files(pattern="**/*.py", path="...") — glob for files
      - await search_code(pattern="...", path="...", glob="*.py") — regex search
      - await run_bash(cmd="...", timeout=30) — run a shell command
      - asyncio.gather() for parallel operations

    The namespace persists between calls for the same agent_id.
    Only print() output is returned.
    """
    return ptc_wrapper.execute_code(code, agent_id)


if __name__ == "__main__":
    mcp.run()

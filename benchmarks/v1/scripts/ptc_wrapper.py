#!/usr/bin/env python3
"""Thin CLI wrapper for PTC execution.

Provides a standalone execution environment mimicking PTC behavior:
- Persistent namespace (via pickle, keyed by agent_id)
- Async tool functions (read_file, search_code, run_bash, list_files)
- Only print() output is returned to caller

Usage:
    echo 'print("hello")' | python3 scripts/ptc_wrapper.py --agent-id bench-ptc --role explorer
    python3 scripts/ptc_wrapper.py --agent-id bench-ptc --role explorer --code-file task1.py
    python3 scripts/ptc_wrapper.py --agent-id bench-ptc --role explorer -c 'print(1+1)'

The PTC agent can also call mcp__local-ptc__ptc_execute directly if available.
This wrapper is a fallback for standalone testing.
"""
from __future__ import annotations

import argparse
import asyncio
import io
import json
import os
import pickle
import sys
from contextlib import redirect_stdout
from pathlib import Path

NAMESPACE_DIR = Path(__file__).resolve().parent.parent / ".ptc_namespaces"
WORKSPACE = Path(__file__).resolve().parent.parent  # project root


# ── Tool functions (async, mimicking PTC built-ins) ────────────


async def read_file(path: str) -> str:
    """Read a file from the workspace."""
    full = WORKSPACE / path if not os.path.isabs(path) else Path(path)
    return full.read_text(encoding="utf-8")


async def list_files(pattern: str = "**/*.py", path: str = "") -> list[str]:
    """Glob for files in workspace."""
    base = WORKSPACE / path if path else WORKSPACE
    return sorted(str(p.relative_to(WORKSPACE)) for p in base.glob(pattern))


async def search_code(pattern: str, path: str = "", glob: str = "*.py") -> list[dict]:
    """Search for regex pattern in files. Returns list of {file, line, text}."""
    import re
    base = WORKSPACE / path if path else WORKSPACE
    results = []
    for py_file in base.rglob(glob):
        if "__pycache__" in str(py_file):
            continue
        try:
            lines = py_file.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError):
            continue
        for i, line in enumerate(lines, 1):
            if re.search(pattern, line):
                results.append({
                    "file": str(py_file.relative_to(WORKSPACE)),
                    "line": i,
                    "text": line.strip()[:200],
                })
    return results


async def run_bash(cmd: str, timeout: int = 30) -> dict:
    """Run a bash command and return stdout/stderr."""
    proc = await asyncio.create_subprocess_shell(
        cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=str(WORKSPACE),
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        return {"stdout": "", "stderr": "TIMEOUT", "returncode": -1}
    return {
        "stdout": stdout.decode("utf-8", errors="replace"),
        "stderr": stderr.decode("utf-8", errors="replace"),
        "returncode": proc.returncode,
    }


# ── Namespace persistence ──────────────────────────────────────


def load_namespace(agent_id: str) -> dict:
    """Load persistent namespace from pickle file."""
    ns_file = NAMESPACE_DIR / f"{agent_id}.pkl"
    if ns_file.exists():
        try:
            with open(ns_file, "rb") as f:
                return pickle.load(f)
        except Exception:
            return {}
    return {}


def save_namespace(agent_id: str, ns: dict) -> None:
    """Save namespace to pickle file (only serializable items)."""
    NAMESPACE_DIR.mkdir(parents=True, exist_ok=True)
    ns_file = NAMESPACE_DIR / f"{agent_id}.pkl"
    # Filter to serializable items only
    safe = {}
    for k, v in ns.items():
        if k.startswith("_") or callable(v):
            continue
        try:
            pickle.dumps(v)
            safe[k] = v
        except (pickle.PicklingError, TypeError, AttributeError):
            pass
    with open(ns_file, "wb") as f:
        pickle.dump(safe, f)


# ── Execution ──────────────────────────────────────────────────


def execute_code(code: str, agent_id: str) -> str:
    """Execute code in persistent namespace, capture print output."""
    ns = load_namespace(agent_id)

    # Inject tool functions and standard imports
    ns.update({
        "read_file": read_file,
        "list_files": list_files,
        "search_code": search_code,
        "run_bash": run_bash,
        "asyncio": asyncio,
        "json": json,
        "os": os,
        "Path": Path,
    })

    # Capture stdout
    buf = io.StringIO()

    # Wrap code in async main if it uses await
    if "await " in code:
        # Wrap in async function
        indented = "\n".join("    " + line for line in code.splitlines())
        wrapped = f"async def __ptc_main__():\n{indented}\n"
        try:
            exec(compile(wrapped, "<ptc>", "exec"), ns)
            with redirect_stdout(buf):
                asyncio.run(ns["__ptc_main__"]())
        except Exception as e:
            buf.write(f"ERROR: {type(e).__name__}: {e}\n")
    else:
        try:
            with redirect_stdout(buf):
                exec(compile(code, "<ptc>", "exec"), ns)
        except Exception as e:
            buf.write(f"ERROR: {type(e).__name__}: {e}\n")

    save_namespace(agent_id, ns)
    return buf.getvalue()


def main() -> None:
    parser = argparse.ArgumentParser(description="PTC wrapper for benchmark")
    parser.add_argument("--agent-id", required=True, help="Persistent agent ID")
    parser.add_argument("--role", default="explorer", help="Agent role")
    parser.add_argument("--code-file", help="Path to Python code file")
    parser.add_argument("-c", "--code", help="Inline Python code")
    parser.add_argument("--reset", action="store_true", help="Reset namespace")
    args = parser.parse_args()

    if args.reset:
        ns_file = NAMESPACE_DIR / f"{args.agent_id}.pkl"
        if ns_file.exists():
            ns_file.unlink()
        print("Namespace reset.")
        return

    # Get code from: -c flag, --code-file, or stdin
    if args.code:
        code = args.code
    elif args.code_file:
        code = Path(args.code_file).read_text(encoding="utf-8")
    else:
        code = sys.stdin.read()

    if not code.strip():
        print("No code provided.", file=sys.stderr)
        sys.exit(1)

    output = execute_code(code, args.agent_id)
    print(output, end="")


if __name__ == "__main__":
    main()

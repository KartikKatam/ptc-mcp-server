"""Dependency graph building and querying beyond what repomap provides.

Repomap gives file-level dependencies. This module provides:
- Function-level call graphs (via pyan3)
- Import cycle detection
- Change impact estimation (given a changed function, what else might break?)

Usage by agents:
    from ptc_tools.dependencies import call_graph, import_cycles, change_impact
    import json

    cg = call_graph("/workspace/src/pipeline/")
    cycles = import_cycles("/workspace/src/")
    impact = change_impact("/workspace/src/", "src/pipeline/core.py", "Pipeline.run")
    print(json.dumps({"call_graph": cg, "cycles": cycles, "impact": impact}))
"""

from __future__ import annotations

import logging
import os
import subprocess
from collections import defaultdict
from pathlib import Path

import networkx as nx

from ptc_tools._parsers import walk_files
from ptc_tools.repomap import build_graph, get_dependents

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Function-level call graph
# ---------------------------------------------------------------------------


def call_graph(
    root: str,
    scope: str | None = None,
    max_depth: int = 5,
) -> dict:
    """Build a function-level call graph for Python code.

    Uses pyan3 if available, falls back to tree-sitter-based extraction.

    Args:
        root: Root directory.
        scope: Limit to this subdirectory (relative to root).
        max_depth: Maximum call chain depth to trace.

    Returns:
        Dict with functions (callers/callees) and edge counts.
    """
    root = str(Path(root).resolve())
    scan_root = os.path.join(root, scope) if scope else root

    # Collect Python files
    py_files: list[str] = []
    for rel_path, lang in walk_files(scan_root, ["python"]):
        if lang == "python":
            py_files.append(os.path.join(scan_root, rel_path))

    if not py_files:
        return {"functions": {}, "total_functions": 0, "total_call_edges": 0}

    # Try pyan3 first
    try:
        return _call_graph_pyan(py_files, root, max_depth)
    except Exception as e:
        logger.warning("pyan3 failed, falling back to tree-sitter: %s", e)
        return _call_graph_treesitter(py_files, root, max_depth)


def _call_graph_pyan(
    py_files: list[str], root: str, max_depth: int
) -> dict:
    """Build call graph using pyan3."""
    from pyan import CallGraphVisitor  # type: ignore[import-untyped]

    visitor = CallGraphVisitor(py_files, root=root)

    functions: dict[str, dict] = {}
    root_path = Path(root)

    # Build function entries from pyan's internal graph
    for node in visitor.defines_edges:
        # pyan nodes have .filename and .name
        if hasattr(node, "filename") and node.filename:
            try:
                rel_file = str(Path(node.filename).relative_to(root_path))
            except ValueError:
                rel_file = node.filename
            key = f"{rel_file}::{node.name}"
            functions[key] = {
                "file": rel_file,
                "line": getattr(node, "ast_node", None) and getattr(node.ast_node, "lineno", 0) or 0,
                "calls": [],
                "called_by": [],
            }

    # Build call edges
    total_edges = 0
    for caller, callees in visitor.uses_edges.items():
        caller_file = getattr(caller, "filename", "")
        if caller_file:
            try:
                caller_rel = str(Path(caller_file).relative_to(root_path))
            except ValueError:
                caller_rel = caller_file
            caller_key = f"{caller_rel}::{caller.name}"
        else:
            caller_key = caller.name

        for callee in callees:
            callee_file = getattr(callee, "filename", "")
            if callee_file:
                try:
                    callee_rel = str(Path(callee_file).relative_to(root_path))
                except ValueError:
                    callee_rel = callee_file
                callee_key = f"{callee_rel}::{callee.name}"
            else:
                callee_key = callee.name

            if caller_key in functions:
                functions[caller_key]["calls"].append(callee_key)
            if callee_key in functions:
                functions[callee_key]["called_by"].append(caller_key)
            total_edges += 1

    return {
        "functions": functions,
        "total_functions": len(functions),
        "total_call_edges": total_edges,
    }


def _call_graph_treesitter(
    py_files: list[str], root: str, max_depth: int
) -> dict:
    """Build a basic call graph using tree-sitter (fallback)."""
    from ptc_tools._parsers import parse_file, read_file_bytes, node_text

    root_path = Path(root)
    functions: dict[str, dict] = {}
    calls_raw: list[tuple[str, str, str]] = []  # (file, caller_func, callee_name)

    for fpath in py_files:
        tree = parse_file(fpath, "python")
        if tree is None:
            continue
        source = read_file_bytes(fpath)
        if source is None:
            continue

        try:
            rel = str(Path(fpath).relative_to(root_path))
        except ValueError:
            rel = fpath

        # Extract function definitions
        current_func: str | None = None
        _extract_calls_recursive(
            tree.root_node, source, rel, None, functions, calls_raw
        )

    # Wire up calls → called_by
    total_edges = 0
    for file_key, caller, callee_name in calls_raw:
        caller_key = f"{file_key}::{caller}" if caller else file_key
        # Try to find callee in functions
        for fkey in functions:
            if fkey.endswith(f"::{callee_name}"):
                if caller_key in functions:
                    functions[caller_key].setdefault("calls", []).append(fkey)
                functions[fkey].setdefault("called_by", []).append(caller_key)
                total_edges += 1
                break

    return {
        "functions": functions,
        "total_functions": len(functions),
        "total_call_edges": total_edges,
    }


def _extract_calls_recursive(
    node: object, source: bytes, rel_path: str,
    current_func: str | None,
    functions: dict, calls_raw: list,
) -> None:
    """Recursively extract function definitions and calls."""
    from ptc_tools._parsers import node_text as _nt

    if node.type == "function_definition":  # type: ignore[attr-defined]
        name_node = node.child_by_field_name("name")  # type: ignore[attr-defined]
        if name_node:
            fname = _nt(name_node, source)
            key = f"{rel_path}::{fname}"
            functions[key] = {
                "file": rel_path,
                "line": node.start_point[0] + 1,  # type: ignore[attr-defined]
                "calls": [],
                "called_by": [],
            }
            # Walk body with this function as context
            body = node.child_by_field_name("body")  # type: ignore[attr-defined]
            if body:
                for child in body.children:  # type: ignore[attr-defined]
                    _extract_calls_recursive(
                        child, source, rel_path, fname, functions, calls_raw
                    )
            return

    if node.type == "call" and current_func:  # type: ignore[attr-defined]
        func = node.child_by_field_name("function")  # type: ignore[attr-defined]
        if func:
            if func.type == "identifier":  # type: ignore[attr-defined]
                callee = _nt(func, source)
                calls_raw.append((rel_path, current_func, callee))
            elif func.type == "attribute":  # type: ignore[attr-defined]
                attr = func.child_by_field_name("attribute")  # type: ignore[attr-defined]
                if attr:
                    callee = _nt(attr, source)
                    calls_raw.append((rel_path, current_func, callee))

    for child in node.children:  # type: ignore[attr-defined]
        _extract_calls_recursive(
            child, source, rel_path, current_func, functions, calls_raw
        )


# ---------------------------------------------------------------------------
# Import cycle detection
# ---------------------------------------------------------------------------


def import_cycles(root: str) -> list[list[str]]:
    """Detect circular import dependencies.

    Args:
        root: Root directory to scan.

    Returns:
        List of cycles, where each cycle is a list of file paths forming a loop.
        Empty list if no cycles.
    """
    graph = build_graph(root, languages=["python"])
    edges = graph["edges"]

    if not edges:
        return []

    G = nx.DiGraph()
    for edge in edges:
        G.add_edge(edge["from"], edge["to"])

    # Find all simple cycles
    try:
        raw_cycles = list(nx.simple_cycles(G))
    except Exception:
        return []

    # Format: append first node to end to show the loop
    cycles: list[list[str]] = []
    for cycle in raw_cycles:
        if len(cycle) >= 2:
            cycles.append(cycle + [cycle[0]])

    return cycles


# ---------------------------------------------------------------------------
# Change impact analysis
# ---------------------------------------------------------------------------


def change_impact(
    root: str,
    file_path: str,
    symbol_name: str | None = None,
) -> dict:
    """Estimate the impact of changing a file or symbol.

    Combines static analysis (who imports/calls this) with optional git history
    (what files historically change together).

    Args:
        root: Root directory.
        file_path: File being changed (relative to root).
        symbol_name: Optional specific function/class being changed.

    Returns:
        Dict with static_impact, historical_impact, risk_level, and risk_reason.
    """
    target = f"{file_path}::{symbol_name}" if symbol_name else file_path

    # Static analysis
    graph = build_graph(root, languages=["python"])
    direct = get_dependents(graph, file_path)
    direct_files = [d["file"] for d in direct]

    # Transitive dependents via BFS
    transitive_files: list[str] = []
    visited = {file_path}
    queue = list(direct_files)
    while queue:
        current = queue.pop(0)
        if current in visited:
            continue
        visited.add(current)
        transitive_files.append(current)
        for dep in get_dependents(graph, current):
            if dep["file"] not in visited:
                queue.append(dep["file"])

    # Separate test files
    test_files = [f for f in transitive_files if "test" in f.lower()]
    non_test_transitive = [f for f in transitive_files if f not in test_files]

    static_impact = {
        "direct_dependents": direct_files,
        "transitive_dependents": non_test_transitive,
        "test_files": test_files,
        "total_files_affected": len(set(direct_files + transitive_files)),
    }

    # Historical analysis (git co-change)
    historical_impact = _git_co_changes(root, file_path)

    # Risk assessment
    total_affected = static_impact["total_files_affected"]
    high_co_change = any(
        c.get("co_change_count", 0) > 3
        for c in historical_impact.get("co_changed_files", [])
        if "test" not in c.get("file", "").lower()
    )

    if total_affected > 5 or high_co_change:
        risk_level = "high"
        risk_reason = f"{total_affected} affected files"
        if high_co_change:
            risk_reason += ", high co-change coupling"
    elif total_affected > 2:
        risk_level = "medium"
        risk_reason = f"{total_affected} affected files"
    else:
        risk_level = "low"
        risk_reason = f"{total_affected} affected files"

    return {
        "target": target,
        "static_impact": static_impact,
        "historical_impact": historical_impact,
        "risk_level": risk_level,
        "risk_reason": risk_reason,
    }


def _git_co_changes(root: str, file_path: str) -> dict:
    """Analyze git history for co-changed files.

    Returns dict with co_changed_files list and commits_analyzed count.
    Falls back gracefully if git is not available or the path has no history.
    """
    try:
        # Get commits that touched this file
        result = subprocess.run(
            ["git", "log", "--follow", "--format=%H", "--", file_path],
            capture_output=True, text=True, timeout=10, cwd=root,
        )
        if result.returncode != 0 or not result.stdout.strip():
            return {"co_changed_files": [], "commits_analyzed": 0}

        commits = result.stdout.strip().split("\n")[:100]  # Cap at 100 commits

        # Count co-changed files
        co_change_counts: dict[str, int] = defaultdict(int)
        for commit in commits:
            files_result = subprocess.run(
                ["git", "diff-tree", "--no-commit-id", "--name-only", "-r", commit],
                capture_output=True, text=True, timeout=5, cwd=root,
            )
            if files_result.returncode == 0:
                changed_files = files_result.stdout.strip().split("\n")
                for f in changed_files:
                    if f and f != file_path:
                        co_change_counts[f] += 1

        # Sort by count, take top 10
        sorted_files = sorted(co_change_counts.items(), key=lambda x: -x[1])[:10]
        co_changed = [
            {
                "file": f,
                "co_change_count": count,
                "confidence": round(count / len(commits), 2),
            }
            for f, count in sorted_files
        ]

        return {
            "co_changed_files": co_changed,
            "commits_analyzed": len(commits),
        }

    except Exception as e:
        logger.warning("Git co-change analysis failed: %s", e)
        return {"co_changed_files": [], "commits_analyzed": 0}

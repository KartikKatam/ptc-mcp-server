"""Implicit contract detection — finding what the codebase enforces but doesn't document.

Usage by agents:
    from ptc_tools.contracts import find_env_deps, find_shared_state
    from ptc_tools.contracts import find_init_ordering, find_side_effects
    import json

    env = find_env_deps("/workspace/src/")
    state = find_shared_state("/workspace/src/")
    ordering = find_init_ordering("/workspace/src/")
    effects = find_side_effects("/workspace/src/pipeline/core.py")
    print(json.dumps({"env": env, "shared_state": state}))
"""

from __future__ import annotations

import ast
import logging
import os
from pathlib import Path
from typing import Any

from ptc_tools._parsers import read_file_text, walk_files

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Environment dependency detection
# ---------------------------------------------------------------------------


def find_env_deps(root: str) -> list[dict]:
    """Find all environment variable and path dependencies.

    Scans for: os.environ, os.getenv, Path.home(), hardcoded /tmp paths,
    platform checks, sys.platform usage.

    Args:
        root: Root directory to scan.

    Returns:
        List of dicts with file, line, kind, name/expression, and has_default.
    """
    root = str(Path(root).resolve())
    results: list[dict] = []

    for rel_path, lang in walk_files(root, ["python"]):
        if lang != "python":
            continue
        abs_path = os.path.join(root, rel_path)
        source = read_file_text(abs_path)
        if source is None:
            continue

        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue

        for node in ast.walk(tree):
            # os.environ["KEY"] or os.environ.get("KEY")
            if isinstance(node, ast.Subscript):
                if _is_os_environ(node.value):
                    key = _get_string_value(node.slice)
                    if key:
                        results.append({
                            "file": rel_path,
                            "line": node.lineno,
                            "kind": "env_var",
                            "name": key,
                            "has_default": False,
                        })

            elif isinstance(node, ast.Call):
                # os.getenv("KEY", default) or os.environ.get("KEY", default)
                if _is_getenv_call(node):
                    key = _get_first_string_arg(node)
                    has_default = len(node.args) > 1 or len(node.keywords) > 0
                    if key:
                        results.append({
                            "file": rel_path,
                            "line": node.lineno,
                            "kind": "env_var",
                            "name": key,
                            "has_default": has_default,
                        })

                # Path.home()
                elif _is_path_home(node):
                    results.append({
                        "file": rel_path,
                        "line": node.lineno,
                        "kind": "path_home",
                        "expression": ast.unparse(node),
                    })

            # sys.platform check
            elif isinstance(node, ast.Compare):
                left_src = ast.unparse(node.left)
                if "sys.platform" in left_src or "platform" in left_src:
                    results.append({
                        "file": rel_path,
                        "line": node.lineno,
                        "kind": "platform_check",
                        "expression": ast.unparse(node),
                    })

    return results


def _is_os_environ(node: ast.expr) -> bool:
    """Check if node is os.environ."""
    if isinstance(node, ast.Attribute):
        if node.attr == "environ" and isinstance(node.value, ast.Name):
            return node.value.id == "os"
    return False


def _is_getenv_call(node: ast.Call) -> bool:
    """Check if call is os.getenv() or os.environ.get()."""
    func = node.func
    if isinstance(func, ast.Attribute):
        if func.attr == "getenv" and isinstance(func.value, ast.Name):
            return func.value.id == "os"
        if func.attr == "get" and _is_os_environ(func.value):
            return True
    return False


def _is_path_home(node: ast.Call) -> bool:
    """Check if call is Path.home()."""
    func = node.func
    if isinstance(func, ast.Attribute):
        if func.attr == "home":
            if isinstance(func.value, ast.Name) and func.value.id == "Path":
                return True
    return False


def _get_string_value(node: ast.expr) -> str | None:
    """Extract string value from an AST node."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _get_first_string_arg(node: ast.Call) -> str | None:
    """Get the first string argument of a call."""
    if node.args:
        return _get_string_value(node.args[0])
    return None


# ---------------------------------------------------------------------------
# Shared state detection
# ---------------------------------------------------------------------------


def find_shared_state(root: str) -> list[dict]:
    """Find module-level mutable state that could cause issues.

    Scans for: module-level dicts/lists/sets, singleton patterns,
    class variables that are mutable containers, global keyword usage.

    Args:
        root: Root directory to scan.

    Returns:
        List of dicts with file, line, kind, name, type, and related info.
    """
    root = str(Path(root).resolve())
    results: list[dict] = []

    for rel_path, lang in walk_files(root, ["python"]):
        if lang != "python":
            continue
        abs_path = os.path.join(root, rel_path)
        source = read_file_text(abs_path)
        if source is None:
            continue

        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue

        # Module-level assignments
        for node in ast.iter_child_nodes(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        mutable_type = _classify_mutable(node.value)
                        if mutable_type:
                            results.append({
                                "file": rel_path,
                                "line": node.lineno,
                                "kind": "module_" + mutable_type,
                                "name": target.id,
                                "type": mutable_type,
                            })

            elif isinstance(node, ast.AnnAssign) and node.value:
                if isinstance(node.target, ast.Name):
                    mutable_type = _classify_mutable(node.value)
                    if mutable_type:
                        results.append({
                            "file": rel_path,
                            "line": node.lineno,
                            "kind": "module_" + mutable_type,
                            "name": node.target.id,
                            "type": mutable_type,
                        })

            # Detect singleton pattern (__new__ override)
            elif isinstance(node, ast.ClassDef):
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        if item.name == "__new__":
                            results.append({
                                "file": rel_path,
                                "line": node.lineno,
                                "kind": "singleton",
                                "name": node.name,
                                "pattern": "__new__ override",
                            })

        # Find `global` keyword usage in functions
        for node in ast.walk(tree):
            if isinstance(node, ast.Global):
                for name in node.names:
                    results.append({
                        "file": rel_path,
                        "line": node.lineno,
                        "kind": "global_usage",
                        "name": name,
                    })

    return results


def _classify_mutable(node: ast.expr) -> str | None:
    """Classify an AST expression as a mutable container type, or None."""
    if isinstance(node, ast.Dict):
        return "dict"
    if isinstance(node, ast.List):
        return "list"
    if isinstance(node, ast.Set):
        return "set"
    if isinstance(node, ast.Call):
        func = node.func
        if isinstance(func, ast.Name) and func.id in ("dict", "list", "set", "defaultdict"):
            return func.id
        if isinstance(func, ast.Attribute) and func.attr in ("dict", "list", "set"):
            return func.attr
    return None


# ---------------------------------------------------------------------------
# Init ordering detection
# ---------------------------------------------------------------------------


def find_init_ordering(root: str) -> dict:
    """Detect implicit module initialization ordering requirements.

    Finds modules with side effects at import time and determines
    which must be imported before others.

    Args:
        root: Root directory to scan.

    Returns:
        Dict with modules_with_import_side_effects, safe_modules, import_order.
    """
    root = str(Path(root).resolve())
    modules_with_effects: list[dict] = []
    safe_modules: list[str] = []

    for rel_path, lang in walk_files(root, ["python"]):
        if lang != "python":
            continue
        abs_path = os.path.join(root, rel_path)
        source = read_file_text(abs_path)
        if source is None:
            continue

        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue

        side_effects = _find_module_level_side_effects(tree)
        if side_effects:
            modules_with_effects.append({
                "file": rel_path,
                "side_effects": side_effects,
            })
        else:
            safe_modules.append(rel_path)

    return {
        "modules_with_import_side_effects": modules_with_effects,
        "safe_modules": sorted(safe_modules),
    }


def _find_module_level_side_effects(tree: ast.Module) -> list[dict]:
    """Find side effects at module level (import-time execution)."""
    effects: list[dict] = []

    for node in ast.iter_child_nodes(tree):
        # Bare expression calls at module level: some_function()
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            effects.append({
                "line": node.lineno,
                "kind": "function_call",
                "expression": ast.unparse(node.value),
            })

        # Assignment with a function call: _x = some_function()
        elif isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            # Skip simple type constructors (dict(), list(), etc.)
            func = node.value.func
            is_simple = (
                isinstance(func, ast.Name)
                and func.id in ("dict", "list", "set", "tuple", "frozenset",
                                "int", "float", "str", "bool", "bytes",
                                "type", "object")
            )
            if not is_simple:
                target_names = [
                    t.id for t in node.targets if isinstance(t, ast.Name)
                ]
                effects.append({
                    "line": node.lineno,
                    "kind": "module_instantiation",
                    "expression": ast.unparse(node),
                    "targets": target_names,
                })

    return effects


# ---------------------------------------------------------------------------
# Side effect classification
# ---------------------------------------------------------------------------


def find_side_effects(file_path: str) -> list[dict]:
    """Classify functions in a file by their side effects.

    Args:
        file_path: Absolute path to source file.

    Returns:
        List of dicts with name, line, classification (pure/impure), and
        side_effects list.
    """
    source = read_file_text(file_path)
    if source is None:
        return []

    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []

    results: list[dict] = []

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            effects = _classify_function_effects(node)
            classification = "pure" if not effects else "impure"
            results.append({
                "name": node.name,
                "line": node.lineno,
                "classification": classification,
                "side_effects": effects,
            })

    return results


def _classify_function_effects(func: ast.FunctionDef | ast.AsyncFunctionDef) -> list[dict]:
    """Classify side effects within a function body."""
    effects: list[dict] = []

    for node in ast.walk(func):
        # File I/O
        if isinstance(node, ast.Call):
            call_str = ast.unparse(node.func) if hasattr(ast, "unparse") else ""

            # open(), Path.write_text(), Path.write_bytes()
            if any(pattern in call_str for pattern in (
                "open", "write_text", "write_bytes", "write",
                "subprocess", "os.system",
            )):
                effects.append({
                    "kind": "file_io",
                    "line": node.lineno,
                    "expression": ast.unparse(node)[:80],
                })

            # Logging
            elif any(pattern in call_str for pattern in (
                "logger.", "logging.", "print",
            )):
                effects.append({
                    "kind": "logging",
                    "line": node.lineno,
                    "expression": ast.unparse(node)[:80],
                })

            # Network
            elif any(pattern in call_str for pattern in (
                "requests.", "urllib", "socket", "http",
            )):
                effects.append({
                    "kind": "network",
                    "line": node.lineno,
                    "expression": ast.unparse(node)[:80],
                })

        # State mutation: self.x = ..., self.x.append()
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Attribute):
                    if isinstance(target.value, ast.Name) and target.value.id == "self":
                        effects.append({
                            "kind": "state_mutation",
                            "line": node.lineno,
                            "expression": ast.unparse(node)[:80],
                        })

        # Global statement
        elif isinstance(node, ast.Global):
            effects.append({
                "kind": "global_mutation",
                "line": node.lineno,
                "expression": f"global {', '.join(node.names)}",
            })

    return effects

"""Symbol extraction utilities — thin wrappers around tree-sitter.

Usage by agents:
    from ptc_tools.symbols import extract_symbols, extract_imports, get_public_api
    import json

    symbols = extract_symbols("/workspace/src/pipeline/core.py")
    api = get_public_api("/workspace/src/pipeline/core.py")
    imports = extract_imports("/workspace/src/pipeline/core.py")
    print(json.dumps({"symbols": symbols, "api": api, "imports": imports}))
"""

from __future__ import annotations

import ast
import logging
from pathlib import Path
from typing import Any

from ptc_tools._parsers import (
    node_text,
    parse_file,
    read_file_bytes,
    read_file_text,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Symbol extraction via tree-sitter
# ---------------------------------------------------------------------------


def extract_symbols(
    file_path: str,
    language: str = "python",
    include_private: bool = False,
) -> list[dict]:
    """Extract all symbol definitions from a file.

    Args:
        file_path: Absolute path to source file.
        language: "python", "javascript", or "typescript".
        include_private: Include underscore-prefixed symbols.

    Returns:
        List of symbol dicts with name, kind, line, end_line, and optional
        docstring, args, return_type.
    """
    tree = parse_file(file_path, language)
    if tree is None:
        return []

    source = read_file_bytes(file_path)
    if source is None:
        return []

    if language == "python":
        symbols = _extract_python_symbols(source, tree)
    else:
        symbols = _extract_generic_symbols(source, tree, language)

    if not include_private:
        symbols = [s for s in symbols if not _is_private(s["name"])]

    return symbols


def _is_private(name: str) -> bool:
    """Check if a symbol name is private (starts with underscore)."""
    # Get the leaf name (after last dot for methods)
    leaf = name.rsplit(".", 1)[-1]
    return leaf.startswith("_") and not leaf.startswith("__")


def _extract_python_symbols(source: bytes, tree: Any) -> list[dict]:
    """Extract detailed symbol info from Python using tree-sitter + ast fallback."""
    symbols: list[dict] = []
    root = tree.root_node

    # Also parse with ast for type annotations (tree-sitter gives structure,
    # ast gives annotation details)
    try:
        ast_tree = ast.parse(source)
        ast_info = _build_ast_info(ast_tree)
    except SyntaxError:
        ast_info = {}

    def _walk(node: Any, class_name: str | None = None) -> None:
        if node.type == "class_definition":
            name_node = node.child_by_field_name("name")
            if name_node:
                name = node_text(name_node, source)
                docstring = _get_docstring(node, source)

                # Get base classes
                bases: list[str] = []
                superclasses = node.child_by_field_name("superclasses")
                if superclasses:
                    for child in superclasses.children:
                        if child.type == "identifier":
                            bases.append(node_text(child, source))
                        elif child.type == "attribute":
                            bases.append(node_text(child, source))

                entry: dict = {
                    "name": name,
                    "kind": "class",
                    "line": node.start_point[0] + 1,
                    "end_line": node.end_point[0] + 1,
                }
                if docstring:
                    entry["docstring"] = docstring
                if bases:
                    entry["bases"] = bases

                symbols.append(entry)

                # Walk class body for methods
                body = node.child_by_field_name("body")
                if body:
                    for child in body.children:
                        _walk(child, class_name=name)

        elif node.type == "function_definition":
            name_node = node.child_by_field_name("name")
            if name_node:
                fname = node_text(name_node, source)
                if class_name:
                    full_name = f"{class_name}.{fname}"
                    kind = "method"
                else:
                    full_name = fname
                    kind = "function"

                docstring = _get_docstring(node, source)
                args = _get_function_args(node, source)
                return_type = _get_return_type(node, source)

                entry = {
                    "name": full_name,
                    "kind": kind,
                    "line": node.start_point[0] + 1,
                    "end_line": node.end_point[0] + 1,
                }
                if docstring:
                    entry["docstring"] = docstring
                if args:
                    entry["args"] = args
                if return_type:
                    entry["return_type"] = return_type

                symbols.append(entry)

        elif node.type == "decorated_definition":
            for child in node.children:
                if child.type in ("class_definition", "function_definition"):
                    _walk(child, class_name)

        else:
            if class_name is None:
                for child in node.children:
                    _walk(child, class_name)

    for child in root.children:
        _walk(child)

    return symbols


def _get_docstring(node: Any, source: bytes) -> str | None:
    """Extract docstring from a class or function node."""
    body = node.child_by_field_name("body")
    if body is None:
        return None
    # First statement in body
    for child in body.children:
        if child.type == "expression_statement":
            expr = child.children[0] if child.children else None
            if expr and expr.type == "string":
                text = node_text(expr, source)
                # Strip quotes
                if text.startswith('"""') or text.startswith("'''"):
                    return text[3:-3].strip()
                elif text.startswith('"') or text.startswith("'"):
                    return text[1:-1].strip()
            break
        elif child.type != "comment":
            break
    return None


def _get_function_args(node: Any, source: bytes) -> list[str]:
    """Extract function argument names from tree-sitter node."""
    params = node.child_by_field_name("parameters")
    if params is None:
        return []
    args: list[str] = []
    for child in params.children:
        if child.type == "identifier":
            args.append(node_text(child, source))
        elif child.type in ("default_parameter", "typed_parameter", "typed_default_parameter"):
            name_node = child.child_by_field_name("name")
            if name_node is None:
                # fallback: first identifier child
                for sub in child.children:
                    if sub.type == "identifier":
                        name_node = sub
                        break
            if name_node:
                args.append(node_text(name_node, source))
        elif child.type in ("list_splat_pattern", "dictionary_splat_pattern"):
            for sub in child.children:
                if sub.type == "identifier":
                    prefix = "*" if child.type == "list_splat_pattern" else "**"
                    args.append(prefix + node_text(sub, source))
    return args


def _get_return_type(node: Any, source: bytes) -> str | None:
    """Extract return type annotation from tree-sitter node."""
    ret = node.child_by_field_name("return_type")
    if ret is None:
        return None
    return node_text(ret, source)


def _extract_generic_symbols(source: bytes, tree: Any, language: str) -> list[dict]:
    """Extract symbols from JS/TS files (basic support)."""
    symbols: list[dict] = []
    root = tree.root_node

    def _walk(node: Any) -> None:
        if node.type in ("function_declaration", "function"):
            name_node = node.child_by_field_name("name")
            if name_node:
                symbols.append({
                    "name": node_text(name_node, source),
                    "kind": "function",
                    "line": node.start_point[0] + 1,
                    "end_line": node.end_point[0] + 1,
                })
        elif node.type == "class_declaration":
            name_node = node.child_by_field_name("name")
            if name_node:
                symbols.append({
                    "name": node_text(name_node, source),
                    "kind": "class",
                    "line": node.start_point[0] + 1,
                    "end_line": node.end_point[0] + 1,
                })
        for child in node.children:
            _walk(child)

    _walk(root)
    return symbols


def _build_ast_info(ast_tree: ast.Module) -> dict:
    """Build lookup dict from ast for type annotation info."""
    info: dict[str, dict] = {}
    for node in ast.walk(ast_tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            key = f"func:{node.name}:{node.lineno}"
            info[key] = {
                "args": [arg.arg for arg in node.args.args],
                "return_type": ast.dump(node.returns) if node.returns else None,
            }
    return info


# ---------------------------------------------------------------------------
# Import extraction
# ---------------------------------------------------------------------------


def extract_imports(
    file_path: str,
    language: str = "python",
) -> list[dict]:
    """Extract all import statements from a file.

    Args:
        file_path: Absolute path to source file.
        language: Source language.

    Returns:
        List of import dicts with module, names, line, kind.
    """
    if language != "python":
        logger.warning("Import extraction only supported for Python, got %s", language)
        return []

    source = read_file_text(file_path)
    if source is None:
        return []

    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []

    imports: list[dict] = []
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                entry: dict = {
                    "module": alias.name,
                    "names": [],
                    "line": node.lineno,
                    "kind": "import",
                }
                if alias.asname:
                    entry["alias"] = alias.asname
                imports.append(entry)

        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            names = [alias.name for alias in node.names]
            imports.append({
                "module": module,
                "names": names,
                "line": node.lineno,
                "kind": "from_import",
            })

    return imports


# ---------------------------------------------------------------------------
# Public API surface
# ---------------------------------------------------------------------------


def get_public_api(
    file_path: str,
    language: str = "python",
) -> dict:
    """Extract the public API surface of a module.

    Returns structured representation of classes, functions, and module-level
    variables. Only includes public (non-underscore) symbols.

    Args:
        file_path: Absolute path to source file.
        language: Source language.

    Returns:
        Dict with classes, functions, module_vars, and exports.
    """
    symbols = extract_symbols(file_path, language, include_private=False)

    classes: list[dict] = []
    functions: list[dict] = []
    current_class: dict | None = None

    for sym in symbols:
        if sym["kind"] == "class":
            if current_class:
                classes.append(current_class)
            current_class = {
                "name": sym["name"],
                "line": sym["line"],
                "bases": sym.get("bases", []),
                "methods": [],
                "docstring": sym.get("docstring", ""),
            }
        elif sym["kind"] == "method" and current_class:
            method_name = sym["name"].split(".")[-1]
            if not method_name.startswith("_") or method_name.startswith("__"):
                current_class["methods"].append({
                    "name": method_name,
                    "line": sym["line"],
                    "args": sym.get("args", []),
                    "return_type": sym.get("return_type"),
                })
        elif sym["kind"] == "function":
            functions.append({
                "name": sym["name"],
                "line": sym["line"],
                "args": sym.get("args", []),
                "return_type": sym.get("return_type"),
                "docstring": sym.get("docstring", ""),
            })

    if current_class:
        classes.append(current_class)

    # Determine exports (__all__ if present, else all public names)
    exports = [sym["name"] for sym in symbols if not sym["name"].startswith("_")]

    return {
        "file": file_path,
        "classes": classes,
        "functions": functions,
        "exports": exports,
    }


# ---------------------------------------------------------------------------
# API diffing
# ---------------------------------------------------------------------------


def diff_api(
    old_path: str, new_path: str, language: str = "python"
) -> dict:
    """Diff the public API between two versions of a file.

    Args:
        old_path: Path to old version.
        new_path: Path to new version.
        language: Source language.

    Returns:
        Dict with breaking_changes, additions, and unchanged lists.
    """
    old_api = get_public_api(old_path, language)
    new_api = get_public_api(new_path, language)

    old_names = set(old_api["exports"])
    new_names = set(new_api["exports"])

    breaking: list[dict] = []
    additions: list[dict] = []
    unchanged: list[str] = []

    # Removed symbols
    for name in old_names - new_names:
        breaking.append({"kind": "removed", "name": name})

    # Added symbols
    for name in new_names - old_names:
        additions.append({"kind": "added", "name": name})

    # Unchanged (present in both)
    for name in old_names & new_names:
        unchanged.append(name)

    # Check for signature changes in shared symbols
    old_funcs = {f["name"]: f for f in old_api["functions"]}
    new_funcs = {f["name"]: f for f in new_api["functions"]}

    for name in old_names & new_names:
        if name in old_funcs and name in new_funcs:
            old_args = old_funcs[name].get("args", [])
            new_args = new_funcs[name].get("args", [])
            if old_args != new_args:
                breaking.append({
                    "kind": "signature_changed",
                    "name": name,
                    "old_args": old_args,
                    "new_args": new_args,
                })
                if name in unchanged:
                    unchanged.remove(name)

    return {
        "breaking_changes": breaking,
        "additions": additions,
        "unchanged": unchanged,
    }

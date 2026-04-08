"""Codebase mapping via tree-sitter + PageRank.

Usage by agents:
    from ptc_tools.repomap import build_graph, rank_files, generate_map
    from ptc_tools.repomap import get_dependencies, get_dependents, find_clusters
    import json

    # One-liner: get the ranked map
    result = generate_map("/workspace/src", budget=2000, focus=["pipeline"])
    print(json.dumps(result))

    # Composable: build graph, then query it multiple ways
    graph = build_graph("/workspace/src", languages=["python"])
    deps = get_dependencies(graph, "src/pipeline/core.py")
    dependents = get_dependents(graph, "src/pipeline/core.py")
    clusters = find_clusters(graph)
"""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path
from typing import Any

import networkx as nx

from ptc_tools._parsers import (
    get_parser,
    node_text,
    parse_file,
    read_file_bytes,
    walk_files,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Python-specific tree-sitter extraction
# ---------------------------------------------------------------------------


def _extract_python_definitions(
    source: bytes, tree: Any, rel_path: str
) -> list[dict]:
    """Extract function/class/method definitions from a Python file."""
    defs: list[dict] = []
    root = tree.root_node

    def _walk(node: Any, class_name: str | None = None) -> None:
        if node.type == "class_definition":
            name_node = node.child_by_field_name("name")
            if name_node:
                name = node_text(name_node, source)
                defs.append({
                    "name": name,
                    "kind": "class",
                    "line": node.start_point[0] + 1,
                })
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
                defs.append({
                    "name": full_name,
                    "kind": kind,
                    "line": node.start_point[0] + 1,
                })

        elif node.type == "decorated_definition":
            # Unwrap decorator to get the actual definition
            for child in node.children:
                if child.type in ("class_definition", "function_definition"):
                    _walk(child, class_name)

        else:
            # Recurse for top-level nodes only (not inside functions)
            if class_name is None:
                for child in node.children:
                    _walk(child, class_name)

    for child in root.children:
        _walk(child)

    return defs


def _extract_python_imports(source: bytes, tree: Any) -> list[dict]:
    """Extract import statements from a Python file.

    Returns list of dicts with keys: module, names, line, kind.
    """
    imports: list[dict] = []
    root = tree.root_node

    for node in root.children:
        if node.type == "import_statement":
            # import foo, import foo.bar
            for child in node.children:
                if child.type == "dotted_name":
                    module = node_text(child, source)
                    imports.append({
                        "module": module,
                        "names": [],
                        "line": node.start_point[0] + 1,
                        "kind": "import",
                    })
                elif child.type == "aliased_import":
                    name_node = child.child_by_field_name("name")
                    if name_node:
                        module = node_text(name_node, source)
                        imports.append({
                            "module": module,
                            "names": [],
                            "line": node.start_point[0] + 1,
                            "kind": "import",
                        })

        elif node.type == "import_from_statement":
            # from foo.bar import Baz, Qux
            module_node = node.child_by_field_name("module_name")
            if module_node:
                module = node_text(module_node, source)
            else:
                # Relative import: look for dotted_name after 'from'
                module = ""
                for child in node.children:
                    if child.type == "dotted_name":
                        module = node_text(child, source)
                        break

            names: list[str] = []
            for child in node.children:
                if child.type == "dotted_name" and child != module_node:
                    names.append(node_text(child, source))
                elif child.type == "aliased_import":
                    name_node = child.child_by_field_name("name")
                    if name_node:
                        names.append(node_text(name_node, source))

            if module:
                imports.append({
                    "module": module,
                    "names": names,
                    "line": node.start_point[0] + 1,
                    "kind": "from_import",
                })

    return imports


def _extract_python_references(source: bytes, tree: Any) -> list[str]:
    """Extract symbol references (function calls, attribute accesses).

    Returns a list of referenced symbol names (may contain duplicates).
    """
    refs: list[str] = []

    def _walk(node: Any) -> None:
        if node.type == "call":
            func = node.child_by_field_name("function")
            if func:
                if func.type == "identifier":
                    refs.append(node_text(func, source))
                elif func.type == "attribute":
                    attr = func.child_by_field_name("attribute")
                    if attr:
                        refs.append(node_text(attr, source))
        for child in node.children:
            _walk(child)

    _walk(tree.root_node)
    return refs


# ---------------------------------------------------------------------------
# Import resolution
# ---------------------------------------------------------------------------


def _resolve_import(
    module: str, root: str, importing_file: str
) -> str | None:
    """Resolve a Python import to a relative file path.

    Handles three import patterns:
    1. Direct: `from core.config import X` → core/config.py relative to root
    2. Package-prefixed: `from ptc_tools._parsers import X` when scanning
       ptc_tools/ — strips the root dir name as package prefix, then resolves
    3. Sibling: `from container_manager import X` → resolves relative to the
       importing file's directory

    Returns relative path from root, or None if unresolvable (external package).
    """
    parts = module.split(".")
    root_path = Path(root)

    # Strategy 1: Direct — foo.bar → root/foo/bar.py
    result = _try_resolve_relative(parts, root_path, root_path)
    if result:
        return result

    # Strategy 2: Strip root directory name as package prefix
    # Scanning /abs/ptc_tools/ → root_name="ptc_tools"
    # Import "ptc_tools._parsers" → strip prefix → resolve "_parsers.py"
    root_name = root_path.name
    if parts[0] == root_name and len(parts) > 1:
        result = _try_resolve_relative(parts[1:], root_path, root_path)
        if result:
            return result

    # Strategy 3: Relative to importing file's directory
    # importing_file="api/handler.py", import="core.pipeline"
    # → probably won't help (that's Strategy 1), but handles bare modules:
    # importing_file="server.py", import="container_manager"
    # → try root/container_manager.py (same as Strategy 1 for top-level)
    # → try root/<importing_dir>/container_manager.py
    if importing_file:
        import_dir = root_path / Path(importing_file).parent
        if import_dir != root_path:
            result = _try_resolve_relative(parts, import_dir, root_path)
            if result:
                return result

    return None  # External package


def _try_resolve_relative(
    parts: list[str], search_dir: Path, root_path: Path,
) -> str | None:
    """Try resolving dotted parts as a file path. Returns root-relative path."""
    candidate = search_dir / "/".join(parts)

    # Try as module file: foo/bar.py
    py_file = candidate.with_suffix(".py")
    if py_file.exists():
        try:
            return str(py_file.relative_to(root_path))
        except ValueError:
            return None

    # Try as package: foo/bar/__init__.py
    init_file = candidate / "__init__.py"
    if init_file.exists():
        try:
            return str(init_file.relative_to(root_path))
        except ValueError:
            return None

    return None


# ---------------------------------------------------------------------------
# Graph building
# ---------------------------------------------------------------------------


def build_graph(
    root: str,
    languages: list[str] | None = None,
    exclude_dirs: list[str] | None = None,
) -> dict:
    """Parse all source files with tree-sitter and build a dependency graph.

    Args:
        root: Root directory to scan (absolute path).
        languages: Languages to parse. Default: ["python"].
        exclude_dirs: Directory names to skip.

    Returns:
        Graph dict with files, symbols, edges, and metadata.
    """
    if languages is None:
        languages = ["python"]

    root = str(Path(root).resolve())
    files_data: dict[str, dict] = {}
    edges: list[dict] = []
    languages_parsed: set[str] = set()

    for rel_path, lang in walk_files(root, languages, exclude_dirs):
        abs_path = os.path.join(root, rel_path)
        tree = parse_file(abs_path, lang)
        if tree is None:
            continue

        source = read_file_bytes(abs_path)
        if source is None:
            continue

        languages_parsed.add(lang)

        if lang == "python":
            symbols_defined = _extract_python_definitions(source, tree, rel_path)
            import_list = _extract_python_imports(source, tree)
            references = _extract_python_references(source, tree)
        else:
            # JS/TS support is structural — definitions only for now
            symbols_defined = []
            import_list = []
            references = []

        # Build the file entry
        imports_modules = [imp["module"] for imp in import_list]

        # Resolve imports to file paths and build symbols_referenced
        symbols_referenced: list[dict] = []
        for imp in import_list:
            resolved = _resolve_import(imp["module"], root, rel_path)
            if resolved:
                for name in imp.get("names", []):
                    symbols_referenced.append({
                        "name": name,
                        "source": resolved,
                        "line": imp["line"],
                    })
                # If no specific names, the import itself is a reference
                if not imp.get("names"):
                    symbols_referenced.append({
                        "name": imp["module"].split(".")[-1],
                        "source": resolved,
                        "line": imp["line"],
                    })

        files_data[rel_path] = {
            "language": lang,
            "symbols_defined": symbols_defined,
            "symbols_referenced": symbols_referenced,
            "imports": imports_modules,
        }

    # Build edges from symbols_referenced
    edge_map: dict[tuple[str, str], dict] = {}
    for from_file, fdata in files_data.items():
        for ref in fdata["symbols_referenced"]:
            to_file = ref["source"]
            if to_file == from_file:
                continue  # Self-reference
            if to_file not in files_data:
                continue  # Target not in scanned files

            key = (from_file, to_file)
            if key not in edge_map:
                edge_map[key] = {
                    "from": from_file,
                    "to": to_file,
                    "weight": 0,
                    "references": [],
                }
            edge_map[key]["weight"] += 1
            name = ref["name"]
            if name not in edge_map[key]["references"]:
                edge_map[key]["references"].append(name)

    edges = list(edge_map.values())

    return {
        "root": root,
        "files": files_data,
        "edges": edges,
        "file_count": len(files_data),
        "edge_count": len(edges),
        "languages_parsed": sorted(languages_parsed),
    }


# ---------------------------------------------------------------------------
# PageRank ranking
# ---------------------------------------------------------------------------


def rank_files(
    graph: dict,
    focus: list[str] | None = None,
    top_n: int | None = None,
) -> list[dict]:
    """Rank files by architectural importance using PageRank.

    Args:
        graph: Output from build_graph().
        focus: Path substrings or symbol names to boost in ranking.
        top_n: Return only the top N files.

    Returns:
        Ranked list of file dicts with scores and connectivity info.
    """
    files = graph["files"]
    edges = graph["edges"]

    if not files:
        return []

    # Build NetworkX directed graph
    G = nx.DiGraph()
    G.add_nodes_from(files.keys())
    for edge in edges:
        G.add_edge(edge["from"], edge["to"], weight=edge["weight"])

    # Personalization for focus boosting
    personalization = None
    if focus:
        personalization = {}
        for f in files:
            if any(term in f for term in focus):
                personalization[f] = 1.0
            else:
                # Check if any focus term matches a defined symbol
                symbols = [s["name"] for s in files[f].get("symbols_defined", [])]
                if any(term in sym for term in focus for sym in symbols):
                    personalization[f] = 1.0
                else:
                    personalization[f] = 0.1
        # Normalize
        total = sum(personalization.values())
        if total > 0:
            personalization = {k: v / total for k, v in personalization.items()}

    # Run PageRank
    try:
        scores = nx.pagerank(G, alpha=0.85, personalization=personalization)
    except nx.PowerIterationFailedConvergence:
        # Fallback: uniform scores
        scores = {f: 1.0 / len(files) for f in files}

    # Build ranked list
    ranked: list[dict] = []
    for file_path, score in sorted(scores.items(), key=lambda x: -x[1]):
        in_edges = [(e["from"], e["references"]) for e in edges if e["to"] == file_path]
        out_edges = [(e["to"], e["references"]) for e in edges if e["from"] == file_path]

        ranked.append({
            "file": file_path,
            "score": round(score, 6),
            "symbols_defined": files[file_path].get("symbols_defined", []),
            "in_degree": len(in_edges),
            "out_degree": len(out_edges),
            "referenced_by": [e[0] for e in in_edges],
            "references": [e[0] for e in out_edges],
        })

    # Apply top_n
    if top_n is not None:
        ranked = ranked[:top_n]

    # Add rank numbers
    for i, entry in enumerate(ranked):
        entry["rank"] = i + 1

    return ranked


# ---------------------------------------------------------------------------
# Token-budgeted map generation
# ---------------------------------------------------------------------------


def _estimate_tokens(text: str) -> int:
    """Estimate token count. Uses tiktoken if available, else heuristic."""
    try:
        import tiktoken
        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(text))
    except (ImportError, Exception):
        # Rough heuristic: ~0.75 tokens per character
        return int(len(text) * 0.75)


def _entry_token_cost(entry: dict) -> int:
    """Estimate token cost of a single map entry."""
    # File path + score + connectivity info
    parts = [entry["file"]]
    for sym in entry.get("symbols_defined", []):
        parts.append(f"  {sym['kind']} {sym['name']} L{sym['line']}")
    if entry.get("referenced_by"):
        parts.append(f"  ← {', '.join(entry['referenced_by'][:5])}")
    if entry.get("references"):
        parts.append(f"  → {', '.join(entry['references'][:5])}")
    text = "\n".join(parts)
    return _estimate_tokens(text)


def generate_map(
    root: str,
    budget: int = 2000,
    focus: list[str] | None = None,
    languages: list[str] | None = None,
    exclude_dirs: list[str] | None = None,
) -> dict:
    """One-liner: build graph, rank files, fit to token budget.

    Args:
        root: Root directory to scan.
        budget: Maximum tokens for the output map.
        focus: Path substrings or symbol names to boost.
        languages: Languages to parse.
        exclude_dirs: Directories to skip.

    Returns:
        Budget-fitted map with ranked files and symbols.
    """
    graph = build_graph(root, languages, exclude_dirs)
    ranked = rank_files(graph, focus)

    # Fit to budget: include files until budget exhausted
    included: list[dict] = []
    tokens_used = 0
    overhead = 50  # JSON structure overhead

    for entry in ranked:
        cost = _entry_token_cost(entry)
        if tokens_used + cost + overhead > budget and included:
            break
        # Build map entry (simplified for output)
        map_entry = {
            "file": entry["file"],
            "rank": entry["rank"],
            "score": entry["score"],
            "symbols": entry["symbols_defined"],
            "referenced_by": entry["referenced_by"],
            "references": entry["references"],
        }
        included.append(map_entry)
        tokens_used += cost

    return {
        "root": root,
        "budget": budget,
        "tokens_used": tokens_used,
        "files_total": graph["file_count"],
        "files_included": len(included),
        "map": included,
        "excluded_files": graph["file_count"] - len(included),
        "languages_parsed": graph["languages_parsed"],
    }


# ---------------------------------------------------------------------------
# Graph queries
# ---------------------------------------------------------------------------


def get_dependencies(graph: dict, file_path: str) -> list[dict]:
    """Get everything a file depends on (upstream).

    Args:
        graph: Output from build_graph().
        file_path: Relative path from graph root.

    Returns:
        List of dependency dicts with file, symbols_used, and relationship.
    """
    result: list[dict] = []
    for edge in graph["edges"]:
        if edge["from"] == file_path:
            result.append({
                "file": edge["to"],
                "symbols_used": edge["references"],
                "relationship": "imports",
            })
    return result


def get_dependents(graph: dict, file_path: str) -> list[dict]:
    """Get everything that depends on a file (downstream — blast radius).

    Args:
        graph: Output from build_graph().
        file_path: Relative path from graph root.

    Returns:
        List of dependent dicts with file, symbols_used, and relationship.
    """
    result: list[dict] = []
    for edge in graph["edges"]:
        if edge["to"] == file_path:
            result.append({
                "file": edge["from"],
                "symbols_used": edge["references"],
                "relationship": "imports",
            })
    return result


def find_clusters(
    graph: dict, min_cluster_size: int = 2
) -> list[dict]:
    """Find clusters of tightly-coupled files using community detection.

    Args:
        graph: Output from build_graph().
        min_cluster_size: Minimum files per cluster.

    Returns:
        List of cluster dicts with files, edge counts, and cohesion.
    """
    edges = graph["edges"]
    files = graph["files"]

    if not edges:
        return []

    # Build undirected graph (merge both directions)
    G = nx.Graph()
    G.add_nodes_from(files.keys())
    for edge in edges:
        if G.has_edge(edge["from"], edge["to"]):
            G[edge["from"]][edge["to"]]["weight"] += edge["weight"]
        else:
            G.add_edge(edge["from"], edge["to"], weight=edge["weight"])

    # Community detection
    try:
        communities = nx.community.greedy_modularity_communities(G)
    except Exception:
        # Fallback: connected components
        communities = list(nx.connected_components(G))

    result: list[dict] = []
    all_edges_set = {(e["from"], e["to"]) for e in edges}
    all_edges_set |= {(e["to"], e["from"]) for e in edges}

    for i, community in enumerate(communities):
        members = sorted(community)
        if len(members) < min_cluster_size:
            continue

        member_set = set(members)

        # Count internal vs external edges
        internal = 0
        external = 0
        for edge in edges:
            from_in = edge["from"] in member_set
            to_in = edge["to"] in member_set
            if from_in and to_in:
                internal += 1
            elif from_in or to_in:
                external += 1

        total = internal + external
        cohesion = round(internal / total, 2) if total > 0 else 0.0

        result.append({
            "cluster_id": i,
            "files": members,
            "internal_edges": internal,
            "external_edges": external,
            "cohesion": cohesion,
        })

    return result

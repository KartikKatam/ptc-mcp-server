"""Two-pass codebase analysis — discover structure, then extract details.

Pass 1: codebase_discover() — build dependency graph, rank files, find clusters.
Pass 2: codebase_extract() — deep per-file analysis of agent-selected files.

The agent provides judgment between passes (which files to analyze deeply).
The tool provides mechanics (parsing, graph algorithms, symbol extraction).

Usage:
    from ptc_tools.recipes.codebase import codebase_discover, codebase_extract
    import json

    # Pass 1: Discovery — agent gets architectural overview
    disc = codebase_discover("/workspace/my_project", top_n=20)
    print(json.dumps(disc, indent=2))
    # Agent reads ranked files, picks interesting ones for deep analysis

    # Pass 2: Extraction — agent picks files, gets detailed analysis
    top_files = [f["file"] for f in disc["ranked_files"][:5]]
    deep = codebase_extract(
        "/workspace/my_project",
        top_files,
        graph=disc["graph"],  # reuse graph from discovery
    )
    print(json.dumps(deep, indent=2))
"""

from __future__ import annotations

import logging
import time

logger = logging.getLogger(__name__)


def codebase_discover(
    root: str,
    *,
    focus: list[str] | None = None,
    languages: list[str] | None = None,
    exclude_dirs: list[str] | None = None,
    top_n: int = 30,
) -> dict:
    """Pass 1: Ranked files + clusters + language stats.

    Builds a file-level dependency graph via tree-sitter, ranks files by
    architectural importance (PageRank), and finds clusters of tightly-coupled
    files. Returns enough context for the agent to decide which files deserve
    deep analysis in Pass 2.

    Args:
        root: Project root directory.
        focus: Optional list of file paths to bias ranking toward.
        languages: Filter to specific languages (e.g., ["python", "typescript"]).
        exclude_dirs: Directories to skip (e.g., ["node_modules", ".venv"]).
        top_n: Max number of ranked files to return.

    Returns:
        {
            "root": str,
            "ranked_files": [
                {"file": str, "rank": int, "score": float,
                 "in_degree": int, "out_degree": int},
                ...
            ],
            "clusters": [
                {"cluster_id": int, "files": list[str], "cohesion": float},
                ...
            ],
            "language_stats": {lang: {"files": int, "lines": int}},
            "graph": dict,  # pass to codebase_extract() to avoid rebuild
            "stats": {
                "total_files": int,
                "total_edges": int,
                "clusters_found": int,
                "time_ms": float,
            },
        }
    """
    from ptc_tools.repomap import build_graph, find_clusters, rank_files

    start = time.monotonic()

    # Build dependency graph
    graph = build_graph(root, languages=languages, exclude_dirs=exclude_dirs)

    # Rank files by architectural importance
    ranked = rank_files(graph, focus=focus, top_n=top_n)

    # Find clusters of tightly-coupled files
    clusters_raw = find_clusters(graph)

    # Build language stats from graph file metadata
    # Graph uses "files" dict (not "nodes" list)
    files_dict = graph.get("files", {})
    language_stats: dict[str, dict[str, int]] = {}
    for finfo in files_dict.values():
        lang = finfo.get("language", "unknown")
        if lang not in language_stats:
            language_stats[lang] = {"files": 0, "lines": 0}
        language_stats[lang]["files"] += 1
        # lines not always present in file entry
        language_stats[lang]["lines"] += finfo.get("lines", 0)

    # Build ranked files — rank_files already includes in_degree/out_degree
    ranked_files = []
    for i, entry in enumerate(ranked):
        fpath = entry.get("file", entry.get("path", ""))
        ranked_files.append({
            "file": fpath,
            "rank": entry.get("rank", i + 1),
            "score": round(entry.get("score", 0.0), 6),
            "in_degree": entry.get("in_degree", 0),
            "out_degree": entry.get("out_degree", 0),
        })

    # Format clusters — find_clusters already returns well-structured dicts
    clusters = []
    for c in clusters_raw:
        clusters.append({
            "cluster_id": c.get("cluster_id", 0),
            "files": c.get("files", []),
            "cohesion": round(c.get("cohesion", c.get("density", 0.0)), 4),
        })

    elapsed = (time.monotonic() - start) * 1000

    return {
        "root": root,
        "ranked_files": ranked_files,
        "clusters": clusters,
        "language_stats": language_stats,
        "graph": graph,
        "stats": {
            "total_files": graph.get("file_count", len(files_dict)),
            "total_edges": graph.get("edge_count", len(graph.get("edges", []))),
            "clusters_found": len(clusters),
            "time_ms": round(elapsed, 1),
        },
    }


def codebase_extract(
    root: str,
    files: list[str],
    *,
    symbols: bool = True,
    dependencies: bool = True,
    side_effects: bool = False,
    graph: dict | None = None,
) -> dict:
    """Pass 2: Deep per-file analysis of agent-selected files.

    For each file the agent chose from Pass 1 results, extract symbols,
    public API, dependencies, dependents, and optionally side effects.
    Reuses the graph from discovery if passed (avoids expensive rebuild).

    Args:
        root: Project root directory.
        files: List of file paths to analyze (agent selects from discovery).
        symbols: Extract symbol definitions (functions, classes, etc.).
        dependencies: Extract dependency relationships.
        side_effects: Classify functions by side effects (slower).
        graph: Reuse graph from codebase_discover() to skip rebuild.

    Returns:
        {
            "files": {
                path: {
                    "symbols": list[dict],     # if symbols=True
                    "public_api": dict,         # if symbols=True
                    "dependencies": list[dict], # if dependencies=True
                    "dependents": list[dict],   # if dependencies=True
                    "side_effects": list[dict], # if side_effects=True
                },
                ...
            },
            "stats": {
                "files_analyzed": int,
                "total_symbols": int,
                "total_dependencies": int,
                "total_dependents": int,
                "time_ms": float,
            },
        }
    """
    from ptc_tools.repomap import build_graph, get_dependencies, get_dependents
    from ptc_tools.symbols import extract_symbols, get_public_api

    start = time.monotonic()

    # Build or reuse graph for dependency lookups
    if graph is None and dependencies:
        graph = build_graph(root)

    result_files: dict[str, dict] = {}
    total_symbols = 0
    total_deps = 0
    total_dependents = 0

    for fpath in files:
        file_result: dict = {}

        # Resolve to absolute path for file-reading operations
        # Graph returns relative paths; extract_symbols/find_side_effects need absolute
        import os

        abs_path = fpath if os.path.isabs(fpath) else os.path.join(root, fpath)

        if symbols:
            # Detect language from extension
            lang = _detect_language(fpath)
            syms = extract_symbols(abs_path, language=lang)
            api = get_public_api(abs_path, language=lang)
            file_result["symbols"] = syms
            file_result["public_api"] = api
            total_symbols += len(syms)

        if dependencies and graph is not None:
            deps = get_dependencies(graph, fpath)
            depts = get_dependents(graph, fpath)
            file_result["dependencies"] = deps
            file_result["dependents"] = depts
            total_deps += len(deps)
            total_dependents += len(depts)

        if side_effects:
            from ptc_tools.contracts import find_side_effects

            effects = find_side_effects(abs_path)
            file_result["side_effects"] = effects

        result_files[fpath] = file_result

    elapsed = (time.monotonic() - start) * 1000

    return {
        "files": result_files,
        "stats": {
            "files_analyzed": len(files),
            "total_symbols": total_symbols,
            "total_dependencies": total_deps,
            "total_dependents": total_dependents,
            "time_ms": round(elapsed, 1),
        },
    }


def _detect_language(file_path: str) -> str:
    """Infer tree-sitter language from file extension."""
    ext_map = {
        ".py": "python",
        ".js": "javascript",
        ".ts": "typescript",
        ".tsx": "typescript",
        ".jsx": "javascript",
        ".rs": "rust",
        ".go": "go",
        ".java": "java",
        ".c": "c",
        ".cpp": "cpp",
        ".h": "c",
        ".hpp": "cpp",
        ".rb": "ruby",
    }
    import os

    _, ext = os.path.splitext(file_path)
    return ext_map.get(ext.lower(), "python")

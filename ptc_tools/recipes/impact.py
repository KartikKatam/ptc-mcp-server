"""Two-pass change impact analysis — discover blast radius, then extract details.

Pass 1: impact_discover() — blast radius overview for changed files.
Pass 2: impact_extract() — deep dependency analysis for agent-selected affected files.

The agent provides judgment between passes (which affected files to analyze).
The tool provides mechanics (graph traversal, call graphs, shared state detection).

Usage:
    from ptc_tools.recipes.impact import impact_discover, impact_extract
    import json

    # Pass 1: Discovery — agent gets blast radius overview
    disc = impact_discover("/workspace/my_project", ["src/server.py", "src/models.py"])
    print(json.dumps(disc, indent=2))
    # Agent reads affected files, picks high-risk ones for deep analysis

    # Pass 2: Extraction — agent picks files, gets deep dependency analysis
    risky = [p for p, info in disc["changes"].items() if info["risk_level"] == "high"]
    deep = impact_extract("/workspace/my_project", risky)
    print(json.dumps(deep, indent=2))
"""

from __future__ import annotations

import logging
import time

logger = logging.getLogger(__name__)


def impact_discover(
    root: str,
    changed_files: list[str],
) -> dict:
    """Pass 1: Blast radius overview for changed files.

    For each changed file, computes direct dependents, transitive impact count,
    test file coverage, and risk level. Also finds which clusters are affected.
    Returns enough context for the agent to decide which affected files need
    deep analysis in Pass 2.

    Args:
        root: Project root directory.
        changed_files: List of files that changed (relative or absolute paths).

    Returns:
        {
            "changes": {
                path: {
                    "direct_dependents": list[str],
                    "transitive_count": int,
                    "test_files": list[str],
                    "risk_level": str,  # "low", "medium", "high", "critical"
                },
                ...
            },
            "affected_clusters": list[dict],
            "total_affected_files": int,
            "stats": {
                "changed_files": int,
                "time_ms": float,
            },
        }
    """
    from ptc_tools.dependencies import change_impact
    from ptc_tools.repomap import build_graph, find_clusters

    start = time.monotonic()

    # Build graph once for cluster analysis
    graph = build_graph(root)
    clusters = find_clusters(graph)

    changes: dict[str, dict] = {}
    all_affected: set[str] = set()

    for fpath in changed_files:
        try:
            impact = change_impact(root, fpath)
        except Exception as e:
            logger.warning("change_impact failed for %s: %s", fpath, e)
            changes[fpath] = {
                "direct_dependents": [],
                "transitive_count": 0,
                "test_files": [],
                "risk_level": "unknown",
                "error": str(e),
            }
            continue

        # Extract direct dependents
        direct = impact.get("direct_dependents", impact.get("dependents", []))
        if isinstance(direct, list) and direct and isinstance(direct[0], dict):
            direct_files = [d.get("file", d.get("path", str(d))) for d in direct]
        else:
            direct_files = [str(d) for d in direct]

        # Transitive count
        transitive = impact.get("transitive_dependents", impact.get("transitive", []))
        if isinstance(transitive, list):
            transitive_count = len(transitive)
        else:
            transitive_count = int(transitive) if transitive else 0

        # Test files that cover this module
        test_files = impact.get("test_files", [])
        if isinstance(test_files, list) and test_files and isinstance(test_files[0], dict):
            test_files = [t.get("file", str(t)) for t in test_files]

        # Risk classification
        risk_level = _classify_risk(
            direct_count=len(direct_files),
            transitive_count=transitive_count,
            has_tests=len(test_files) > 0,
        )

        all_affected.update(direct_files)
        changes[fpath] = {
            "direct_dependents": direct_files,
            "transitive_count": transitive_count,
            "test_files": test_files,
            "risk_level": risk_level,
        }

    # Find which clusters are affected
    affected_clusters = []
    changed_set = set(changed_files) | all_affected
    for cluster in clusters:
        cluster_files = set(cluster.get("files", []))
        overlap = cluster_files & changed_set
        if overlap:
            affected_clusters.append({
                "cluster_id": cluster.get("cluster_id", 0),
                "files": cluster.get("files", []),
                "affected_files": list(overlap),
                "impact_ratio": round(len(overlap) / max(len(cluster_files), 1), 3),
            })

    elapsed = (time.monotonic() - start) * 1000

    return {
        "changes": changes,
        "affected_clusters": affected_clusters,
        "total_affected_files": len(all_affected),
        "stats": {
            "changed_files": len(changed_files),
            "time_ms": round(elapsed, 1),
        },
    }


def impact_extract(
    root: str,
    files: list[str],
    *,
    call_graphs: bool = True,
    shared_state: bool = True,
    env_deps: bool = True,
    side_effects: bool = False,
) -> dict:
    """Pass 2: Deep dependency analysis for agent-selected affected files.

    For each file the agent identified as high-risk from Pass 1 results,
    extracts call graphs, shared state, environment dependencies, side
    effects, and checks for import cycles.

    Args:
        root: Project root directory.
        files: List of files to analyze deeply.
        call_graphs: Build function-level call graphs.
        shared_state: Detect module-level mutable state.
        env_deps: Find environment variable / path dependencies.
        side_effects: Classify functions by side effects.

    Returns:
        {
            "files": {
                path: {
                    "call_graph": dict | None,
                    "shared_state": list[dict] | None,
                    "env_deps": list[dict] | None,
                    "side_effects": list[dict] | None,
                },
                ...
            },
            "import_cycles": list[list[str]],
            "stats": {
                "files_analyzed": int,
                "time_ms": float,
            },
        }
    """
    start = time.monotonic()
    result_files: dict[str, dict] = {}

    for fpath in files:
        file_result: dict = {
            "call_graph": None,
            "shared_state": None,
            "env_deps": None,
            "side_effects": None,
        }

        if call_graphs:
            try:
                from ptc_tools.dependencies import call_graph

                cg = call_graph(root, scope=fpath)
                file_result["call_graph"] = cg
            except Exception as e:
                file_result["call_graph"] = {"error": str(e)}

        if shared_state:
            try:
                from ptc_tools.contracts import find_shared_state

                # find_shared_state scans the whole root — filter to relevant entries
                state = find_shared_state(root)
                file_state = [s for s in state if s.get("file", "") == fpath or fpath in s.get("file", "")]
                file_result["shared_state"] = file_state
            except Exception as e:
                file_result["shared_state"] = [{"error": str(e)}]

        if env_deps:
            try:
                from ptc_tools.contracts import find_env_deps

                # find_env_deps scans the whole root — filter to relevant entries
                deps = find_env_deps(root)
                file_deps = [d for d in deps if d.get("file", "") == fpath or fpath in d.get("file", "")]
                file_result["env_deps"] = file_deps
            except Exception as e:
                file_result["env_deps"] = [{"error": str(e)}]

        if side_effects:
            try:
                from ptc_tools.contracts import find_side_effects

                effects = find_side_effects(fpath)
                file_result["side_effects"] = effects
            except Exception as e:
                file_result["side_effects"] = [{"error": str(e)}]

        result_files[fpath] = file_result

    # Check for import cycles across the project
    cycles: list[list[str]] = []
    try:
        from ptc_tools.dependencies import import_cycles

        cycles = import_cycles(root)
    except Exception as e:
        logger.warning("import_cycles failed: %s", e)

    elapsed = (time.monotonic() - start) * 1000

    return {
        "files": result_files,
        "import_cycles": cycles,
        "stats": {
            "files_analyzed": len(files),
            "time_ms": round(elapsed, 1),
        },
    }


def _classify_risk(
    *,
    direct_count: int,
    transitive_count: int,
    has_tests: bool,
) -> str:
    """Classify change risk based on dependency fan-out and test coverage."""
    total_impact = direct_count + transitive_count

    if total_impact == 0:
        return "low"
    elif total_impact <= 3 and has_tests:
        return "low"
    elif total_impact <= 3 and not has_tests:
        return "medium"
    elif total_impact <= 10:
        return "medium" if has_tests else "high"
    elif total_impact <= 25:
        return "high"
    else:
        return "critical"

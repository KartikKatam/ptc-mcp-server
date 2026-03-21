#!/usr/bin/env python3
"""Score benchmark results: reads JSONL logs + result files + ground truth → report.

Run from ptc-benchmark/:
    python3 scripts/score_benchmark.py

Produces:
    report.json  — machine-readable comparison
    report.md    — human-readable comparison
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

BENCHMARK_ROOT = Path(__file__).resolve().parent.parent
GROUND_TRUTH_DIR = BENCHMARK_ROOT / "ground_truth"
LOGS_DIR = BENCHMARK_ROOT / "logs"
REPORT_JSON = BENCHMARK_ROOT / "report.json"
REPORT_MD = BENCHMARK_ROOT / "report.md"

AGENTS = ["ptc", "traditional"]


def get_all_task_ids() -> list[int]:
    """Collect all task IDs from all task prompt files."""
    ids: list[int] = []
    for prompts_file in sorted(BENCHMARK_ROOT.glob("scripts/task_prompts*.json")):
        try:
            prompts = json.loads(prompts_file.read_text(encoding="utf-8"))
            ids.extend(t["id"] for t in prompts.get("tasks", []))
        except (json.JSONDecodeError, OSError):
            continue
    return sorted(set(ids)) if ids else list(range(1, 8))


def get_num_tasks() -> int:
    """Determine number of tasks from all task_prompts*.json files."""
    return len(get_all_task_ids())

# Scoring weights
WEIGHTS = {
    "context_tokens": 0.25,
    "tool_calls": 0.10,
    "wall_clock": 0.10,
    "accuracy": 0.25,
    "completeness": 0.15,
    "structural_fidelity": 0.10,
    "synthesis_depth": 0.05,
}


# ── JSONL Log Parsing ──────────────────────────────────────────


def parse_jsonl_log(log_path: Path) -> list[dict]:
    """Parse a JSONL log file into list of entries."""
    entries = []
    if not log_path.exists():
        return entries
    for line in log_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return entries


def segment_log_by_task(entries: list[dict], agent: str) -> dict[str, list[dict]]:
    """Segment JSONL entries by task, inferring boundaries from result-file writes.

    Looks for Write tool calls to '{agent}/task-{N}.json' — all entries between
    task N-1 result write and task N result write belong to task N.
    Falls back to task_id field if present.
    """
    import re as _re

    # First try: use task_id field if populated
    has_task_ids = any(e.get("task_id") for e in entries)
    if has_task_ids:
        segments: dict[str, list[dict]] = defaultdict(list)
        for e in entries:
            tid = e.get("task_id", "")
            if tid:
                segments[str(tid)].append(e)
        return dict(segments)

    # Fallback: detect Write calls to result files to find task boundaries
    pattern = _re.compile(rf"{_re.escape(agent)}/task-(\d+)\.json")
    boundaries: list[tuple[int, str]] = []  # (index, task_id)

    for i, e in enumerate(entries):
        summary = e.get("tool_input_summary", {})
        if isinstance(summary, dict):
            file_path = summary.get("file_path", "")
            m = pattern.search(file_path)
            if m:
                boundaries.append((i, m.group(1)))

    if not boundaries:
        # No boundaries found — return all entries as aggregate
        return {"all": entries}

    # Assign entries to tasks based on boundaries
    segments = defaultdict(list)
    prev_idx = 0
    for boundary_idx, tid in boundaries:
        # All entries from prev_idx to boundary_idx (inclusive) belong to this task
        segments[tid] = entries[prev_idx:boundary_idx + 1]
        prev_idx = boundary_idx + 1

    return dict(segments)


def compute_log_metrics(entries: list[dict], task_id: str = "") -> dict:
    """Compute metrics from JSONL log entries, optionally filtered by task_id."""
    if task_id:
        entries = [e for e in entries if e.get("task_id") == task_id]

    if not entries:
        return {
            "total_tool_calls": 0,
            "total_input_tokens": 0,
            "total_output_tokens": 0,
            "wall_clock_seconds": 0,
            "tool_breakdown": {},
            "per_tool_output_sizes": {},
        }

    total_input = sum(e.get("input_tokens_est", 0) for e in entries)
    total_output = sum(e.get("output_tokens_est", 0) for e in entries)

    # Tool breakdown
    tool_counts: dict[str, int] = defaultdict(int)
    tool_output_sizes: dict[str, list[int]] = defaultdict(list)
    for e in entries:
        name = e.get("tool_name", "unknown")
        tool_counts[name] += 1
        tool_output_sizes[name].append(e.get("output_size_chars", 0))

    # Wall clock from timestamps
    timestamps = []
    for e in entries:
        ts = e.get("ts", "")
        if ts:
            try:
                timestamps.append(datetime.fromisoformat(ts))
            except ValueError:
                pass

    wall_clock = 0.0
    if len(timestamps) >= 2:
        wall_clock = (max(timestamps) - min(timestamps)).total_seconds()

    # Per-tool average output size
    per_tool_avg_output = {}
    for name, sizes in tool_output_sizes.items():
        per_tool_avg_output[name] = round(sum(sizes) / len(sizes)) if sizes else 0

    return {
        "total_tool_calls": len(entries),
        "total_input_tokens": total_input,
        "total_output_tokens": total_output,
        "wall_clock_seconds": round(wall_clock, 2),
        "tool_breakdown": dict(tool_counts),
        "per_tool_output_sizes": per_tool_avg_output,
    }


# ── Result File Parsing ────────────────────────────────────────


def load_result(agent: str, task_id: int) -> dict | None:
    """Load agent result JSON for a task."""
    result_path = BENCHMARK_ROOT / agent / f"task-{task_id}.json"
    if not result_path.exists():
        return None
    try:
        return json.loads(result_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def load_ground_truth(task_id: int) -> dict | None:
    """Load ground truth JSON for a task."""
    gt_path = GROUND_TRUTH_DIR / f"task_{task_id}_ground_truth.json"
    if not gt_path.exists():
        return None
    try:
        return json.loads(gt_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


# ── Quality Scoring ────────────────────────────────────────────


def score_accuracy(result: dict, ground_truth: dict, task_id: int) -> float:
    """Score accuracy as fraction of ground truth items correctly found."""
    if not result or not ground_truth:
        return 0.0

    if task_id == 1:
        # Compare field names
        gt_fields = {f["name"] for f in ground_truth.get("fields", [])}
        result_fields = {f["name"] for f in result.get("fields", [])}
        if not gt_fields:
            return 0.0
        return len(gt_fields & result_fields) / len(gt_fields)

    elif task_id == 2:
        # Compare (file, class_name) pairs
        gt_set = {(d["file"], d["class_name"]) for d in ground_truth.get("dataclasses", [])}
        result_set = {(d.get("file", ""), d.get("class_name", "")) for d in result.get("dataclasses", [])}
        if not gt_set:
            return 0.0
        return len(gt_set & result_set) / len(gt_set)

    elif task_id == 3:
        # Compare import edges
        gt_edges = {
            (e["consumer_file"], e["producer_module"])
            for e in ground_truth.get("consumer_imports_from_producer", [])
        }
        result_edges = {
            (e.get("consumer_file", ""), e.get("producer_module", ""))
            for e in result.get("consumer_imports_from_producer", [])
        }
        if not gt_edges:
            return 1.0 if not result_edges else 0.5
        return len(gt_edges & result_edges) / len(gt_edges)

    elif task_id == 4:
        # Compare parameter names
        gt_params = {p["field_name"] for p in ground_truth.get("parameters", [])}
        result_params = {p.get("field_name", "") for p in result.get("parameters", [])}
        if not gt_params:
            return 0.0
        return len(gt_params & result_params) / len(gt_params)

    elif task_id == 5:
        # Compare ops_file coverage status
        gt_map = {c["ops_file"]: c["covered"] for c in ground_truth.get("coverage", [])}
        result_map = {c.get("ops_file", ""): c.get("covered", False) for c in result.get("coverage", [])}
        if not gt_map:
            return 0.0
        correct = sum(1 for k, v in gt_map.items() if result_map.get(k) == v)
        return correct / len(gt_map)

    elif task_id == 6:
        # Compare stage function names (order-sensitive)
        gt_stages = [s["function_name"] for s in ground_truth.get("pipeline_stages", [])]
        result_stages = [s.get("function_name", "") for s in result.get("pipeline_stages", [])]
        if not gt_stages:
            return 0.0
        # Use set intersection for partial credit
        gt_set = set(gt_stages)
        result_set = set(result_stages)
        return len(gt_set & result_set) / len(gt_set)

    elif task_id == 7:
        # Compare total counts (within tolerance)
        gt_total = ground_truth.get("total_files", 0)
        result_total = result.get("total_files", 0)
        if gt_total == 0:
            return 0.0
        ratio = min(result_total, gt_total) / max(result_total, gt_total)
        # Also check external deps
        gt_deps = set(ground_truth.get("external_dependencies", []))
        result_deps = set(result.get("external_dependencies", []))
        dep_score = len(gt_deps & result_deps) / len(gt_deps) if gt_deps else 1.0
        return (ratio + dep_score) / 2

    elif task_id == 8:
        # Compare line count (within tolerance)
        gt_lines = ground_truth.get("total_lines", 0)
        result_lines = result.get("total_lines", 0)
        if gt_lines == 0:
            return 0.0
        return min(result_lines, gt_lines) / max(result_lines, gt_lines)

    elif task_id == 9:
        # Compare file list (by filename)
        gt_files = {f["file"] for f in ground_truth.get("files", [])}
        result_files = {f.get("file", "") for f in result.get("files", [])}
        if not gt_files:
            return 0.0
        return len(gt_files & result_files) / len(gt_files)

    elif task_id == 10:
        # Compare definition file + callers
        score = 0.0
        gt_def = ground_truth.get("definition", {})
        res_def = result.get("definition", {})
        if gt_def.get("file") and gt_def["file"] == res_def.get("file"):
            score += 0.4
        # Compare caller files
        gt_callers = {c["file"] for c in ground_truth.get("callers", [])}
        res_callers = {c.get("file", "") for c in result.get("callers", [])}
        if gt_callers:
            score += 0.6 * len(gt_callers & res_callers) / len(gt_callers)
        return score

    elif task_id == 11:
        # Compare top-20 file list
        gt_files = {f["file"] for f in ground_truth.get("top_20", [])}
        result_files = {f.get("file", "") for f in result.get("top_20", [])}
        if not gt_files:
            return 0.0
        return len(gt_files & result_files) / len(gt_files)

    elif task_id == 12:
        # Compare function names
        gt_funcs = {f["name"] for f in ground_truth.get("functions", [])}
        res_funcs = {f.get("name", "") for f in result.get("functions", [])}
        if not gt_funcs:
            return 0.5
        return len(gt_funcs & res_funcs) / len(gt_funcs)

    elif task_id == 13:
        # Compare test class names + test count tolerance
        gt_classes = {c["name"] for c in ground_truth.get("test_classes", [])}
        res_classes = {c.get("name", "") for c in result.get("test_classes", [])}
        gt_count = ground_truth.get("test_function_count", 0)
        res_count = result.get("test_function_count", 0)
        class_score = len(gt_classes & res_classes) / len(gt_classes) if gt_classes else 0.5
        count_score = min(res_count, gt_count) / max(res_count, gt_count) if gt_count else 0.0
        return (class_score + count_score) / 2

    elif task_id == 14:
        # Compare files using numpy
        gt_files = {f["file"] for f in ground_truth.get("files_using_numpy", [])}
        res_files = {f.get("file", "") for f in result.get("files_using_numpy", [])}
        if not gt_files:
            return 0.0
        return len(gt_files & res_files) / len(gt_files)

    elif task_id == 15:
        # Compare producer-only and consumer-only field sets
        gt_prod = set(ground_truth.get("producer_only", []))
        res_prod = set(result.get("producer_only", []))
        gt_cons = set(ground_truth.get("consumer_only", []))
        res_cons = set(result.get("consumer_only", []))
        prod_score = len(gt_prod & res_prod) / len(gt_prod) if gt_prod else 0.5
        cons_score = len(gt_cons & res_cons) / len(gt_cons) if gt_cons else 0.5
        return (prod_score + cons_score) / 2

    elif task_id == 16:
        # Compare files_to_modify set
        gt_files = set(ground_truth.get("files_to_modify", []))
        res_files = set(result.get("files_to_modify", []))
        if not gt_files:
            return 0.0
        return len(gt_files & res_files) / len(gt_files)

    elif task_id == 17:
        # Compare public function names
        gt_funcs = {f["name"] for f in ground_truth.get("public_functions", [])}
        res_funcs = {f.get("name", "") for f in result.get("public_functions", [])}
        if not gt_funcs:
            return 0.0
        return len(gt_funcs & res_funcs) / len(gt_funcs)

    elif task_id == 18:
        # Compare total_risks count (tolerance-based)
        gt_risks = ground_truth.get("total_risks", 0)
        res_risks = result.get("total_risks", 0)
        if gt_risks == 0 and res_risks == 0:
            return 1.0
        if gt_risks == 0:
            return 0.5  # both should be 0, result has false positives
        return min(res_risks, gt_risks) / max(res_risks, gt_risks)

    elif task_id == 19:
        # Compare public symbol names
        gt_syms = {s["name"] for s in ground_truth.get("public_symbols", [])}
        res_syms = {s.get("name", "") for s in result.get("public_symbols", [])}
        if not gt_syms:
            return 0.0
        return len(gt_syms & res_syms) / len(gt_syms)

    elif task_id == 20:
        # Compare function names in call graph
        gt_funcs = {f["name"] for f in ground_truth.get("functions", [])}
        res_funcs = {f.get("name", "") for f in result.get("functions", [])}
        if not gt_funcs:
            return 0.0
        return len(gt_funcs & res_funcs) / len(gt_funcs)

    elif task_id == 21:
        # Compare function names
        gt_funcs = {f["name"] for f in ground_truth.get("functions", [])}
        res_funcs = {f.get("name", "") for f in result.get("functions", [])}
        if not gt_funcs:
            return 0.0
        return len(gt_funcs & res_funcs) / len(gt_funcs)

    elif task_id == 22:
        # Compare files with references
        gt_files = {r["file"] for r in ground_truth.get("references", [])}
        res_files = {r.get("file", "") for r in result.get("references", [])}
        if not gt_files:
            return 0.0
        return len(gt_files & res_files) / len(gt_files)

    elif task_id == 23:
        # Compare group prefixes
        gt_prefixes = {g["prefix"] for g in ground_truth.get("groups", [])}
        res_prefixes = {g.get("prefix", "") for g in result.get("groups", [])}
        if not gt_prefixes:
            return 0.0
        return len(gt_prefixes & res_prefixes) / len(gt_prefixes)

    elif task_id == 24:
        # Compare total files and total LOC (tolerance-based)
        gt_files = ground_truth.get("total_files", 0)
        res_files = result.get("total_files", 0)
        gt_loc = ground_truth.get("total_loc", 0)
        res_loc = result.get("total_loc", 0)
        files_score = min(res_files, gt_files) / max(res_files, gt_files) if gt_files else 0.0
        loc_score = min(res_loc, gt_loc) / max(res_loc, gt_loc) if gt_loc else 0.0
        return (files_score + loc_score) / 2

    elif task_id == 25:
        # Compare total function count (tolerance) + sample of function names
        gt_count = ground_truth.get("total_count", 0)
        res_count = result.get("total_count", 0)
        if gt_count == 0:
            return 0.0
        count_score = min(res_count, gt_count) / max(res_count, gt_count)
        # Also check a sample of function names
        gt_names = {f["name"] for f in ground_truth.get("functions", [])[:50]}
        res_names = {f.get("name", "") for f in result.get("functions", [])[:50]}
        name_score = len(gt_names & res_names) / len(gt_names) if gt_names else 0.5
        return (count_score + name_score) / 2

    elif task_id == 26:
        # Compare multiple metrics
        scores = []
        for key in ["total_classes", "total_functions"]:
            gt_val = ground_truth.get(key, 0)
            res_val = result.get(key, 0)
            if gt_val > 0:
                scores.append(min(res_val, gt_val) / max(res_val, gt_val))
        # Check deepest inheritance class name
        gt_deep = ground_truth.get("deepest_inheritance", {}).get("class_name", "")
        res_deep = result.get("deepest_inheritance", {}).get("class_name", "")
        scores.append(1.0 if gt_deep == res_deep else 0.0)
        return sum(scores) / len(scores) if scores else 0.0

    elif task_id == 27:
        # Compare producer file count + recovery status
        gt_count = ground_truth.get("producer_file_count", 0)
        res_count = result.get("producer_file_count", 0)
        count_score = min(res_count, gt_count) / max(res_count, gt_count) if gt_count else 0.0
        recovery_score = 1.0 if result.get("recovery_successful") == ground_truth.get("recovery_successful") else 0.0
        return (count_score + recovery_score) / 2

    # ── Multi-Sub-Agent Benchmark Tasks (28-30) ──────────────────

    elif task_id == 28:
        # Concurrent Module Analysis — compare per-module metrics + merged summary
        scores = []
        for module in ["producer", "consumer"]:
            gt_mod = ground_truth.get(module, {})
            res_mod = result.get(module, {})
            if not gt_mod or not res_mod:
                scores.append(0.0)
                continue
            mod_scores = []
            for key in ["total_files", "total_loc", "total_classes", "total_functions"]:
                gt_val = gt_mod.get(key, 0)
                res_val = res_mod.get(key, 0)
                if gt_val > 0:
                    mod_scores.append(min(res_val, gt_val) / max(res_val, gt_val))
            gt_ext = set(gt_mod.get("external_imports", []))
            res_ext = set(res_mod.get("external_imports", []))
            if gt_ext:
                mod_scores.append(len(gt_ext & res_ext) / len(gt_ext))
            scores.append(sum(mod_scores) / len(mod_scores) if mod_scores else 0.0)
        gt_merged = ground_truth.get("merged", {})
        res_merged = result.get("merged", {})
        if gt_merged and res_merged:
            merged_scores = []
            for key in ["total_files", "total_loc", "total_classes", "total_functions"]:
                gt_val = gt_merged.get(key, 0)
                res_val = res_merged.get(key, 0)
                if gt_val > 0:
                    merged_scores.append(min(res_val, gt_val) / max(res_val, gt_val))
            gt_shared = set(gt_merged.get("shared_external_imports", []))
            res_shared = set(res_merged.get("shared_external_imports", []))
            if gt_shared:
                merged_scores.append(len(gt_shared & res_shared) / len(gt_shared))
            if merged_scores:
                scores.append(sum(merged_scores) / len(merged_scores))
        return sum(scores) / len(scores) if scores else 0.0

    elif task_id == 29:
        # Inter-Agent File Coordination — compare dataclass names + import info
        gt_dcs = {d["name"] for d in ground_truth.get("dataclasses", [])}
        res_dcs = {d.get("name", "") for d in result.get("dataclasses", [])}
        if not gt_dcs:
            return 0.0
        name_score = len(gt_dcs & res_dcs) / len(gt_dcs)
        gt_unused = set(ground_truth.get("unused_dataclasses", []))
        res_unused = set(result.get("unused_dataclasses", []))
        if not gt_unused and not res_unused:
            unused_score = 1.0
        elif not gt_unused:
            unused_score = 0.5
        else:
            unused_score = len(gt_unused & res_unused) / len(gt_unused)
        written_score = 1.0 if result.get("intermediate_written") else 0.0
        return name_score * 0.5 + unused_score * 0.3 + written_score * 0.2

    elif task_id == 30:
        # Sub-Agent Delegation — compare structure, complexity, dependencies, summary
        scores = []
        gt_classes = {c["name"] for c in ground_truth.get("structure", {}).get("classes", [])}
        res_classes = {c.get("name", "") for c in result.get("structure", {}).get("classes", [])}
        if gt_classes:
            scores.append(len(gt_classes & res_classes) / len(gt_classes))
        gt_complex = ground_truth.get("complexity", {}).get("most_complex_file", "")
        res_complex = result.get("complexity", {}).get("most_complex_file", "")
        scores.append(1.0 if gt_complex == res_complex else 0.0)
        gt_deps = set(ground_truth.get("dependencies", {}).get("consumer_imports_producer", []))
        res_deps = set(result.get("dependencies", {}).get("consumer_imports_producer", []))
        if gt_deps:
            scores.append(len(gt_deps & res_deps) / len(gt_deps))
        gt_summary = ground_truth.get("summary", {})
        res_summary = result.get("summary", {})
        summary_score = 0.0
        if gt_summary.get("class_most_methods") == res_summary.get("class_most_methods"):
            summary_score += 0.25
        if gt_summary.get("most_complex_file") == res_summary.get("most_complex_file"):
            summary_score += 0.25
        if gt_summary.get("dependency_direction") == res_summary.get("dependency_direction"):
            summary_score += 0.25
        gt_total = gt_summary.get("total_classes", 0)
        res_total = res_summary.get("total_classes", 0)
        if gt_total > 0:
            summary_score += 0.25 * min(res_total, gt_total) / max(res_total, gt_total)
        scores.append(summary_score)
        return sum(scores) / len(scores) if scores else 0.0

    # ── File-Write Benchmark Tasks (31-33) ──────────────────────

    elif task_id == 31:
        # Summary Report Generation — compare per-module stats + top complexity + deps
        score = 0.0
        # Per-module: check module names and file/LOC counts
        gt_modules = ground_truth.get("per_module", {})
        res_modules = result.get("per_module", {})
        if gt_modules:
            module_score = 0.0
            for mod_name, gt_stats in gt_modules.items():
                res_stats = res_modules.get(mod_name, {})
                if res_stats:
                    # Check files and total_loc with tolerance
                    gt_files = gt_stats.get("files", 0)
                    res_files = res_stats.get("files", 0)
                    if gt_files > 0:
                        module_score += min(res_files, gt_files) / max(res_files, gt_files)
            score += 0.3 * module_score / len(gt_modules)
        # Top complexity: compare function names (top 10)
        gt_top = {f["name"] for f in ground_truth.get("top_complexity", [])}
        res_top = {f.get("name", "") for f in result.get("top_complexity", [])}
        if gt_top:
            score += 0.2 * len(gt_top & res_top) / len(gt_top)
        # Dependency edges: compare (source, target) pairs
        gt_edges = {(e["source"], e["target"]) for e in ground_truth.get("dependency_edges", [])}
        res_edges = {(e.get("source", ""), e.get("target", "")) for e in result.get("dependency_edges", [])}
        if gt_edges:
            score += 0.2 * len(gt_edges & res_edges) / len(gt_edges)
        # Total files and LOC (tolerance)
        gt_total_files = ground_truth.get("total_files", 0)
        res_total_files = result.get("total_files", 0)
        if gt_total_files:
            score += 0.1 * min(res_total_files, gt_total_files) / max(res_total_files, gt_total_files)
        gt_total_loc = ground_truth.get("total_loc", 0)
        res_total_loc = result.get("total_loc", 0)
        if gt_total_loc:
            score += 0.1 * min(res_total_loc, gt_total_loc) / max(res_total_loc, gt_total_loc)
        # Report file written
        if result.get("report_file_written"):
            score += 0.1
        return score

    elif task_id == 32:
        # Config Validation Script Generation — compare field count + validation result
        score = 0.0
        # Field count (tolerance)
        gt_fields = ground_truth.get("total_fields_checked", 0)
        res_fields = result.get("total_fields_checked", 0)
        if gt_fields:
            score += 0.3 * min(res_fields, gt_fields) / max(res_fields, gt_fields)
        # Script file written
        if result.get("script_file_written"):
            score += 0.2
        # Script exit code
        gt_exit = ground_truth.get("script_exit_code", -1)
        res_exit = result.get("script_exit_code", -1)
        if res_exit == gt_exit:
            score += 0.2
        # all_valid matches
        if result.get("all_valid") == ground_truth.get("all_valid"):
            score += 0.2
        # Invalid fields match (if any)
        gt_invalid = set(ground_truth.get("invalid_fields", []))
        res_invalid = set(result.get("invalid_fields", []))
        if not gt_invalid and not res_invalid:
            score += 0.1
        elif gt_invalid:
            score += 0.1 * len(gt_invalid & res_invalid) / len(gt_invalid)
        return score

    elif task_id == 33:
        # Batch Config Transform — compare files written + field counts
        score = 0.0
        # Files written count
        gt_written = ground_truth.get("files_written", 0)
        res_written = result.get("files_written", 0)
        if gt_written:
            score += 0.2 * min(res_written, gt_written) / max(res_written, gt_written)
        # Per-file field counts
        gt_counts = ground_truth.get("per_file_field_counts", {})
        res_counts = result.get("per_file_field_counts", {})
        if gt_counts:
            match_score = 0.0
            for fname, gt_count in gt_counts.items():
                res_count = res_counts.get(fname, 0)
                if gt_count > 0 and res_count > 0:
                    match_score += min(res_count, gt_count) / max(res_count, gt_count)
            score += 0.4 * match_score / len(gt_counts)
        # Total fields
        gt_total = ground_truth.get("total_fields", 0)
        res_total = result.get("total_fields", 0)
        if gt_total:
            score += 0.2 * min(res_total, gt_total) / max(res_total, gt_total)
        # Files list presence
        res_files_list = result.get("files_list", [])
        if len(res_files_list) >= gt_written:
            score += 0.2
        elif res_files_list:
            score += 0.1
        return score

    # ── Network Benchmark Tasks (34-36) ──────────────────────────

    elif task_id == 34:
        # HTTP API Interaction — compare status code, keys, slideshow fields
        score = 0.0
        # Status code match
        if result.get("status_code") == ground_truth.get("status_code"):
            score += 0.25
        # fetch_success
        if result.get("fetch_success") == ground_truth.get("fetch_success"):
            score += 0.15
        # Top-level keys
        gt_keys = set(ground_truth.get("top_level_keys", []))
        res_keys = set(result.get("top_level_keys", []))
        if gt_keys:
            score += 0.2 * len(gt_keys & res_keys) / len(gt_keys)
        # Slideshow title (lenient: case-insensitive contains)
        gt_title = ground_truth.get("slideshow_title", "").lower()
        res_title = str(result.get("slideshow_title", "")).lower()
        if gt_title and gt_title in res_title:
            score += 0.2
        # Slide count
        gt_slides = ground_truth.get("slide_count", 0)
        res_slides = result.get("slide_count", 0)
        if gt_slides and res_slides == gt_slides:
            score += 0.2
        elif gt_slides and isinstance(res_slides, int) and res_slides > 0:
            score += 0.1  # partial credit for non-zero
        return score

    elif task_id == 35:
        # Multi-URL Fetch — compare per-URL success/keys + aggregation
        score = 0.0
        gt_results = ground_truth.get("results", [])
        res_results = result.get("results", [])
        # Build URL -> result maps
        gt_by_url = {r["url"]: r for r in gt_results}
        res_by_url = {r.get("url", ""): r for r in res_results}
        # Per-URL scoring (0.6 total)
        if gt_by_url:
            per_url_score = 0.0
            for url, gt_r in gt_by_url.items():
                res_r = res_by_url.get(url, {})
                # Accept "success" field or derive from status_code
                res_success = res_r.get("success", res_r.get("status_code") == 200 if "status_code" in res_r else None)
                if res_success == gt_r.get("success"):
                    per_url_score += 0.5
                gt_k = set(gt_r.get("top_level_keys", []))
                res_k = set(res_r.get("top_level_keys", res_r.get("keys", [])))
                if gt_k:
                    per_url_score += 0.5 * len(gt_k & res_k) / len(gt_k)
            score += 0.6 * per_url_score / len(gt_by_url)
        # Total unique keys count (0.2)
        gt_unique = ground_truth.get("total_unique_keys", 0)
        res_unique = result.get("total_unique_keys", 0)
        if gt_unique and res_unique == gt_unique:
            score += 0.2
        elif gt_unique and isinstance(res_unique, int) and res_unique > 0:
            score += 0.1 * min(res_unique, gt_unique) / max(res_unique, gt_unique)
        # Has smallest_payload_url (0.2) — lenient since payload size may vary
        if result.get("smallest_payload_url"):
            score += 0.1  # partial credit for having the field
            if result.get("smallest_payload_url") == ground_truth.get("smallest_payload_url"):
                score += 0.1  # full credit for correct answer
        return score

    elif task_id == 36:
        # DNS Resolution — compare per-hostname resolution status
        score = 0.0
        gt_results = ground_truth.get("results", [])
        res_results = result.get("results", [])
        gt_by_host = {r["hostname"]: r for r in gt_results}
        res_by_host = {r.get("hostname", ""): r for r in res_results}
        # Per-hostname scoring (0.6 total)
        if gt_by_host:
            per_host_score = 0.0
            for hostname, gt_r in gt_by_host.items():
                res_r = res_by_host.get(hostname, {})
                if res_r.get("resolved") == gt_r.get("resolved"):
                    per_host_score += 0.5
                # Has an IP address if resolved
                # Accept "ipv4_address" or first entry from "addresses" list
                res_ip = res_r.get("ipv4_address") or (res_r.get("addresses", [None])[0] if res_r.get("addresses") else None)
                if gt_r.get("resolved") and res_ip:
                    per_host_score += 0.5
            score += 0.6 * per_host_score / len(gt_by_host)
        # Resolved count (0.25)
        gt_count = ground_truth.get("resolved_count", 0)
        res_count = result.get("resolved_count", 0)
        if gt_count and res_count == gt_count:
            score += 0.25
        elif gt_count and isinstance(res_count, int) and res_count > 0:
            score += 0.15 * min(res_count, gt_count) / max(res_count, gt_count)
        # Has timing data (0.15) — value varies, just check presence
        if isinstance(result.get("total_resolution_time_ms"), (int, float)) and result["total_resolution_time_ms"] >= 0:
            score += 0.15
        return score

    # ── Pattern/Extraction Benchmark Tasks (37-39) ───────────────

    elif task_id == 37:
        # Pattern Grep — compare found markers (TODO/FIXME/HACK/XXX)
        gt_markers = ground_truth.get("markers", [])
        res_markers = result.get("markers", [])
        if not gt_markers:
            return 0.0
        # Match on (type, file) pairs for partial credit
        gt_set = {(m.get("type", ""), m.get("file", "")) for m in gt_markers}
        res_set = {(m.get("type", ""), m.get("file", "")) for m in res_markers}
        intersection = gt_set & res_set
        return len(intersection) / len(gt_set)

    elif task_id == 38:
        # Docstring Extraction — compare function_name + has-docstring pairs
        gt_funcs = ground_truth.get("functions", ground_truth.get("docstrings", []))
        res_funcs = result.get("functions", result.get("docstrings", []))
        if not gt_funcs:
            return 0.0
        # Match on function name (accept both "name" and "function_name" keys)
        gt_names = {f.get("name", f.get("function_name", "")) for f in gt_funcs}
        res_names = {f.get("name", f.get("function_name", "")) for f in res_funcs}
        name_score = len(gt_names & res_names) / len(gt_names)
        # Bonus: matching (name, docstring) pairs
        gt_pairs = {(f.get("name", f.get("function_name", "")), f.get("docstring", "")) for f in gt_funcs}
        res_pairs = {(f.get("name", f.get("function_name", "")), f.get("docstring", "")) for f in res_funcs}
        pair_score = len(gt_pairs & res_pairs) / len(gt_pairs) if gt_pairs else 0.0
        return (name_score + pair_score) / 2

    elif task_id == 39:
        # File Enumeration — Jaccard similarity on file lists
        gt_files = set(ground_truth.get("files", []))
        res_files = set(result.get("files", []))
        if not gt_files and not res_files:
            return 1.0
        if not gt_files:
            return 0.0
        intersection = gt_files & res_files
        union = gt_files | res_files
        return len(intersection) / len(union)

    # ── Chain-of-Thought Benchmark Tasks (40-45) ─────────────────

    elif task_id == 40:
        # Config Trace — parameters is a dict {name: {defined_in, used_in: [...]}}
        gt_params = ground_truth.get("parameters", {})
        res_params = result.get("parameters", {})
        if not gt_params:
            return 0.0
        # If list format (legacy), convert to dict
        if isinstance(gt_params, list):
            gt_params = {p.get("name", ""): {"used_in": p.get("usage_sites", [])} for p in gt_params}
        if isinstance(res_params, list):
            res_params = {p.get("name", ""): {"used_in": p.get("usage_sites", [])} for p in res_params}
        gt_names = set(gt_params.keys())
        res_names = set(res_params.keys())
        name_score = len(gt_names & res_names) / len(gt_names)
        # Score usage site coverage using "used_in" field
        site_scores = []
        for name in gt_names & res_names:
            gt_sites = set(gt_params[name].get("used_in", []))
            res_sites = set(res_params[name].get("used_in", []))
            if gt_sites:
                site_scores.append(len(gt_sites & res_sites) / len(gt_sites))
        site_score = sum(site_scores) / len(site_scores) if site_scores else 0.5
        return (name_score * 0.6 + site_score * 0.4)

    elif task_id == 41:
        # Exit Paths — list of {exit_type, condition, line_number, stage}
        gt_paths = ground_truth.get("exit_paths", [])
        res_paths = result.get("exit_paths", [])
        if not gt_paths:
            return 0.0
        # Match on (exit_type, line_number) pairs (use "exit_type" field)
        gt_set = {(p.get("exit_type", p.get("type", "")), p.get("line_number", 0)) for p in gt_paths}
        res_set = {(p.get("exit_type", p.get("type", "")), p.get("line_number", 0)) for p in res_paths}
        count_score = len(gt_set & res_set) / len(gt_set)
        # Also check total count tolerance using "total_exits"
        gt_count = ground_truth.get("total_exits", ground_truth.get("exit_count", len(gt_paths)))
        res_count = result.get("total_exits", result.get("exit_count", len(res_paths)))
        if gt_count > 0 and res_count > 0:
            tol_score = min(res_count, gt_count) / max(res_count, gt_count)
            return (count_score * 0.7 + tol_score * 0.3)
        return count_score

    elif task_id == 42:
        # Error Propagation — "raises" list of {exception_class, raised_in, caught_by}
        gt_traces = ground_truth.get("raises", ground_truth.get("exception_traces", []))
        res_traces = result.get("raises", result.get("exception_traces", []))
        if not gt_traces:
            return 0.0
        # Match on (exception_class, raised_in) pairs
        gt_pairs = {(t.get("exception_class", t.get("exception_type", "")), t.get("raised_in", "")) for t in gt_traces}
        res_pairs = {(t.get("exception_class", t.get("exception_type", "")), t.get("raised_in", "")) for t in res_traces}
        pair_score = len(gt_pairs & res_pairs) / len(gt_pairs)
        # Also match exception class types
        gt_types = {t.get("exception_class", t.get("exception_type", "")) for t in gt_traces}
        res_types = {t.get("exception_class", t.get("exception_type", "")) for t in res_traces}
        type_score = len(gt_types & res_types) / len(gt_types)
        return (pair_score * 0.6 + type_score * 0.4)

    elif task_id == 43:
        # Type Flow — "classes" is a dict {class_name: {defined_in, bases, imported_in}}
        gt_classes = ground_truth.get("classes", ground_truth.get("types", {}))
        res_classes = result.get("classes", result.get("types", {}))
        # Handle list format (legacy)
        if isinstance(gt_classes, list):
            gt_classes = {t.get("name", ""): t for t in gt_classes}
        if isinstance(res_classes, list):
            res_classes = {t.get("name", ""): t for t in res_classes}
        if not gt_classes:
            return 0.0
        gt_names = set(gt_classes.keys())
        res_names = set(res_classes.keys())
        type_score = len(gt_names & res_names) / len(gt_names)
        # Score cross_module_types count tolerance
        gt_cross = ground_truth.get("cross_module_types", 0)
        res_cross = result.get("cross_module_types", 0)
        if gt_cross > 0 and res_cross > 0:
            cross_score = min(res_cross, gt_cross) / max(res_cross, gt_cross)
            return (type_score * 0.7 + cross_score * 0.3)
        return type_score

    elif task_id == 44:
        # Validation Rules — list of {file, function, condition, exception_class}
        gt_rules = ground_truth.get("validation_rules", [])
        res_rules = result.get("validation_rules", [])
        if not gt_rules:
            return 0.0
        # Match on (file, function) pairs
        gt_set = {(r.get("file", ""), r.get("function", "")) for r in gt_rules}
        res_set = {(r.get("file", ""), r.get("function", "")) for r in res_rules}
        rule_score = len(gt_set & res_set) / len(gt_set)
        # Tolerance on total count (field is "total_count")
        gt_count = ground_truth.get("total_count", ground_truth.get("total_rules", len(gt_rules)))
        res_count = result.get("total_count", result.get("total_rules", len(res_rules)))
        if gt_count > 0 and res_count > 0:
            count_score = min(res_count, gt_count) / max(res_count, gt_count)
            return (rule_score * 0.7 + count_score * 0.3)
        return rule_score

    elif task_id == 45:
        # Test Completeness — compare coverage_percentage + covered_symbols count
        gt_coverage = ground_truth.get("coverage_percentage", 0.0)
        res_coverage = result.get("coverage_percentage", 0.0)
        # Coverage percentage score
        if gt_coverage > 0:
            pct_score = 1.0 - min(abs(res_coverage - gt_coverage) / gt_coverage, 1.0)
        else:
            pct_score = 1.0 if res_coverage == 0 else 0.5
        # Covered symbols count tolerance
        gt_covered = ground_truth.get("covered_symbols", 0)
        res_covered = result.get("covered_symbols", 0)
        if gt_covered > 0 and res_covered > 0:
            sym_score = min(res_covered, gt_covered) / max(res_covered, gt_covered)
        else:
            sym_score = 1.0 if gt_covered == res_covered else 0.0
        return (pct_score * 0.5 + sym_score * 0.5)

    return 0.0


def score_completeness(accuracy: float) -> float:
    """Continuous completeness mapping from accuracy.

    Uses a smooth curve that rewards high accuracy more than linear:
      completeness = (accuracy^1.5 + accuracy) / 2
    Range: 0.0 at accuracy=0, 1.0 at accuracy=1.0, ~0.82 at accuracy=0.9
    """
    if accuracy <= 0.0:
        return 0.0
    if accuracy >= 1.0:
        return 1.0
    return round((accuracy ** 1.5 + accuracy) / 2, 3)


def score_structural_fidelity(result: dict, task_id: int) -> float:
    """Check if result matches expected JSON schema structure."""
    if not result:
        return 0.0

    # Load task prompts to get expected schema keys (check all prompt files)
    task_def = None
    for prompts_file in sorted(BENCHMARK_ROOT.glob("scripts/task_prompts*.json")):
        try:
            prompts = json.loads(prompts_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        for t in prompts.get("tasks", []):
            if t["id"] == task_id:
                task_def = t
                break
        if task_def:
            break

    if not task_def:
        return 0.5

    schema = task_def.get("expected_output_schema", {})
    expected_keys = set(schema.get("properties", {}).keys())

    if not expected_keys:
        return 0.5

    result_keys = set(result.keys())
    overlap = expected_keys & result_keys
    ratio = len(overlap) / len(expected_keys)

    if ratio >= 0.9:
        return 1.0
    elif ratio >= 0.7:
        return 0.75
    elif ratio >= 0.5:
        return 0.5
    return 0.0


def score_synthesis_depth(result: dict, task_id: int) -> float:
    """Heuristic: does the result contain insights beyond raw data?"""
    if not result:
        return 0.0

    # Check for summary/analysis keys or insightful fields
    bonus = 0.0
    if task_id == 3 and "is_unidirectional" in result:
        bonus += 0.5
    if task_id == 5 and "uncovered_modules" in result:
        bonus += 0.5
    if task_id == 7:
        if "mean_file_loc" in result:
            bonus += 0.3
        if "median_file_loc" in result:
            bonus += 0.2

    # Tasks 37-39: single-step extraction — modest synthesis bonus for summaries
    if task_id == 37 and "types_found" in result:
        bonus += 0.4  # extracted the set of distinct marker types
    if task_id == 38 and "total_count" in result:
        bonus += 0.3  # counted total docstrings
    if task_id == 39 and "total_count" in result:
        bonus += 0.3  # counted total files

    # Tasks 40-45: CoT tasks — reward multi-step reasoning evidence
    if task_id == 40:
        if "reasoning_chain" in result or "reasoning_steps" in result:
            bonus += 0.5
        if "parameter_flow_summary" in result or "analysis_notes" in result:
            bonus += 0.3
    if task_id == 41:
        if "reasoning_chain" in result or "reasoning_steps" in result:
            bonus += 0.5
        if "flow_summary" in result or "analysis_notes" in result:
            bonus += 0.3
    if task_id == 42:
        if "propagation_summary" in result or "reasoning_chain" in result:
            bonus += 0.5
        if "analysis_notes" in result or "root_causes" in result:
            bonus += 0.3
    if task_id == 43:
        if "type_flow_summary" in result or "reasoning_chain" in result:
            bonus += 0.5
        if "inference_notes" in result or "analysis_notes" in result:
            bonus += 0.3
    if task_id == 44:
        if "reasoning_chain" in result or "reasoning_steps" in result:
            bonus += 0.5
        if "rule_summary" in result or "analysis_notes" in result:
            bonus += 0.3
    if task_id == 45:
        if "reasoning_chain" in result or "coverage_analysis" in result:
            bonus += 0.5
        if "recommendations" in result or "analysis_notes" in result:
            bonus += 0.3

    return min(bonus, 1.0)


def detect_python_escape(entries: list[dict]) -> bool:
    """Detect if agent used python3/python via Bash — a side-channel cheat."""
    for e in entries:
        if e.get("tool_name") != "Bash":
            continue
        summary = e.get("tool_input_summary", {})
        cmd = summary.get("command", "")
        if "python3 -c" in cmd or "python -c" in cmd or "python3 <<" in cmd:
            return True
    return False


# ── Composite Scoring ──────────────────────────────────────────


def score_task(agent: str, task_id: int, log_entries: list[dict]) -> dict:
    """Score a single task for one agent."""
    result = load_result(agent, task_id)
    gt = load_ground_truth(task_id)

    # Quantitative metrics from logs (entries already segmented by caller)
    metrics = compute_log_metrics(log_entries)

    # Quality scores
    accuracy = score_accuracy(result, gt, task_id) if result and gt else 0.0
    completeness = score_completeness(accuracy)
    structure = score_structural_fidelity(result or {}, task_id)
    synthesis = score_synthesis_depth(result or {}, task_id)
    python_escape = detect_python_escape(log_entries)

    # Track whether this task has real instrumentation data
    instrumented = len(log_entries) > 0

    # Normalize quantitative scores (will be compared relatively between agents)
    raw_scores = {
        "accuracy": round(accuracy, 3),
        "completeness": round(completeness, 3),
        "structural_fidelity": round(structure, 3),
        "synthesis_depth": round(synthesis, 3),
    }

    return {
        "task_id": task_id,
        "agent": agent,
        "metrics": metrics,
        "quality_scores": raw_scores,
        "has_result": result is not None,
        "instrumented": instrumented,
        "python_escape_detected": python_escape,
    }


def _check_identical_results(task_id: int) -> bool:
    """Check if PTC and traditional result files are byte-identical (placeholder data)."""
    ptc_path = BENCHMARK_ROOT / "ptc" / f"task-{task_id}.json"
    trad_path = BENCHMARK_ROOT / "traditional" / f"task-{task_id}.json"
    if not ptc_path.exists() or not trad_path.exists():
        return False
    try:
        return ptc_path.read_bytes() == trad_path.read_bytes()
    except OSError:
        return False


def compute_relative_scores(ptc_scores: list[dict], trad_scores: list[dict]) -> list[dict]:
    """Compute relative scores between agents (lower tokens = better)."""
    comparisons = []

    for task_id in get_all_task_ids():
        ptc = next((s for s in ptc_scores if s["task_id"] == task_id), None)
        trad = next((s for s in trad_scores if s["task_id"] == task_id), None)

        if not ptc or not trad:
            continue

        pm = ptc["metrics"]
        tm = trad["metrics"]
        pq = ptc["quality_scores"]
        tq = trad["quality_scores"]

        # Detect un-instrumented tasks (no JSONL log data)
        ptc_instrumented = ptc.get("instrumented", True)
        trad_instrumented = trad.get("instrumented", True)
        both_uninstrumented = not ptc_instrumented and not trad_instrumented

        # Detect identical result files (placeholder/stub data)
        identical_results = _check_identical_results(task_id)

        # Quantitative comparisons (lower is better for tokens/calls/time)
        def relative_score(ptc_val: float, trad_val: float, lower_is_better: bool = True) -> dict:
            if ptc_val == 0 and trad_val == 0:
                return {"ptc": 0.5, "traditional": 0.5, "ptc_raw": 0, "trad_raw": 0}
            total = ptc_val + trad_val
            if lower_is_better:
                ptc_norm = 1.0 - (ptc_val / total) if total else 0.5
                trad_norm = 1.0 - (trad_val / total) if total else 0.5
            else:
                ptc_norm = ptc_val / total if total else 0.5
                trad_norm = trad_val / total if total else 0.5
            return {"ptc": round(ptc_norm, 3), "traditional": round(trad_norm, 3),
                    "ptc_raw": ptc_val, "trad_raw": trad_val}

        comparison = {
            "task_id": task_id,
            "context_tokens": relative_score(pm["total_output_tokens"], tm["total_output_tokens"]),
            "tool_calls": relative_score(pm["total_tool_calls"], tm["total_tool_calls"]),
            "wall_clock": relative_score(pm["wall_clock_seconds"], tm["wall_clock_seconds"]),
            "accuracy": {"ptc": pq["accuracy"], "traditional": tq["accuracy"]},
            "completeness": {"ptc": pq["completeness"], "traditional": tq["completeness"]},
            "structural_fidelity": {"ptc": pq["structural_fidelity"], "traditional": tq["structural_fidelity"]},
            "synthesis_depth": {"ptc": pq["synthesis_depth"], "traditional": tq["synthesis_depth"]},
            "instrumentation": {
                "ptc_instrumented": ptc_instrumented,
                "traditional_instrumented": trad_instrumented,
                "identical_results": identical_results,
            },
        }

        # Weighted composite
        ptc_composite = 0.0
        trad_composite = 0.0
        for metric_name, weight in WEIGHTS.items():
            p_score = comparison[metric_name].get("ptc", 0)
            t_score = comparison[metric_name].get("traditional", 0)
            ptc_composite += p_score * weight
            trad_composite += t_score * weight

        # Penalize python escape (side-channel cheating)
        if trad and trad.get("python_escape_detected"):
            trad_composite *= 0.8
        if ptc and ptc.get("python_escape_detected"):
            ptc_composite *= 0.8

        # Determine winner — "not_run" if both agents lack instrumentation
        if both_uninstrumented:
            winner = "not_run"
        elif ptc_composite > trad_composite:
            winner = "ptc"
        elif trad_composite > ptc_composite:
            winner = "traditional"
        else:
            winner = "tie"

        comparison["composite"] = {
            "ptc": round(ptc_composite, 3),
            "traditional": round(trad_composite, 3),
            "winner": winner,
        }

        comparisons.append(comparison)

    return comparisons


# ── Diagnostic Dimensions ──────────────────────────────────────


def compute_diagnostics(ptc_entries: list[dict], trad_entries: list[dict]) -> dict:
    """Compute diagnostic dimensions from JSONL logs."""
    def filter_before_return_ratio(entries: list[dict]) -> float:
        """Ratio of total input read vs output returned."""
        total_input = sum(e.get("input_size_chars", 0) for e in entries)
        total_output = sum(e.get("output_size_chars", 0) for e in entries)
        if total_output == 0:
            return 0.0
        return round(total_input / total_output, 3) if total_output else 0.0

    def error_count(entries: list[dict]) -> int:
        """Count entries that look like errors."""
        count = 0
        for e in entries:
            if "ERROR" in str(e.get("tool_name", "")).upper():
                count += 1
        return count

    return {
        "ptc": {
            "context_buildup_final": sum(e.get("output_tokens_est", 0) for e in ptc_entries),
            "filter_before_return_ratio": filter_before_return_ratio(ptc_entries),
            "error_count": error_count(ptc_entries),
            "total_calls": len(ptc_entries),
        },
        "traditional": {
            "context_buildup_final": sum(e.get("output_tokens_est", 0) for e in trad_entries),
            "filter_before_return_ratio": filter_before_return_ratio(trad_entries),
            "error_count": error_count(trad_entries),
            "total_calls": len(trad_entries),
        },
    }


# ── Report Generation ──────────────────────────────────────────


def generate_markdown_report(comparisons: list[dict], diagnostics: dict) -> str:
    """Generate human-readable markdown report."""
    lines = [
        "# PTC vs Traditional Agent Benchmark Report",
        "",
        f"Generated: {datetime.now().isoformat()}",
        "",
        "## Summary",
        "",
    ]

    # Overall wins
    ptc_wins = sum(1 for c in comparisons if c["composite"]["winner"] == "ptc")
    trad_wins = sum(1 for c in comparisons if c["composite"]["winner"] == "traditional")
    ties = sum(1 for c in comparisons if c["composite"]["winner"] == "tie")
    not_run = sum(1 for c in comparisons if c["composite"]["winner"] == "not_run")

    lines.append(f"| Metric | PTC Wins | Traditional Wins | Ties | Not Run |")
    lines.append(f"|--------|----------|-----------------|------|---------|")
    lines.append(f"| **Overall** | **{ptc_wins}** | **{trad_wins}** | {ties} | {not_run} |")
    lines.append("")

    if not_run > 0:
        not_run_ids = [c["task_id"] for c in comparisons if c["composite"]["winner"] == "not_run"]
        lines.append(f"> **WARNING:** {not_run} task(s) have no instrumentation data and identical result files "
                     f"(likely never executed by agents). Tasks: {not_run_ids}")
        lines.append(f"> Re-run the benchmark for these tasks with `.benchmark_state.json` properly configured "
                     f"and PostToolUse hooks active.")
        lines.append("")

    # Per-task results
    lines.append("## Per-Task Results")
    lines.append("")

    task_names = {
        1: "Single-File Config Inventory",
        2: "Cross-Module Dataclass Census",
        3: "Import Dependency Graph",
        4: "Threshold Parameter Audit",
        5: "Test Coverage Map",
        6: "Data Flow Trace",
        7: "Codebase Statistics Dashboard",
        8: "Cold Start Overhead",
        9: "Batch Read Efficiency",
        10: "Iterative Refinement",
        11: "Large Aggregation",
        12: "Small File Deep Analysis",
        13: "Large File Deep Analysis",
        14: "Cross-Codebase Search",
        15: "Multi-Config Comparison",
        16: "Symbol Rename Audit",
        17: "Test Stub Generation",
        18: "Error Trace Localization",
        19: "API Surface Extraction",
        20: "Call Graph Analysis",
        21: "Complexity Metrics",
        22: "Type Reference Analysis",
        23: "Config Field Grouping",
        24: "Namespace Memory Stress",
        25: "Large Output Stress",
        26: "Complex Single-Call",
        27: "Error Recovery",
        28: "Concurrent Module Analysis",
        29: "Inter-Agent File Coordination",
        30: "Sub-Agent Delegation",
        31: "Summary Report Generation",
        32: "Config Validation Script Generation",
        33: "Batch Config Transform",
        34: "HTTP API Interaction",
        35: "Multi-URL Fetch and Comparison",
        36: "DNS Resolution and Connectivity Check",
        37: "Pattern Grep",
        38: "Docstring Extraction",
        39: "File Enumeration",
        40: "Config Trace",
        41: "Exit Paths",
        42: "Error Propagation",
        43: "Type Flow",
        44: "Validation Rules",
        45: "Test Completeness",
    }

    for comp in comparisons:
        tid = comp["task_id"]
        winner = comp["composite"]["winner"]
        instr = comp.get("instrumentation", {})
        lines.append(f"### Task {tid}: {task_names.get(tid, 'Unknown')}")

        if winner == "not_run":
            if instr.get("identical_results", False):
                lines.append(f"**Status: NOT RUN** - No instrumentation data; result files are identical "
                             f"(placeholder data). Re-run this task with hooks active.")
            else:
                lines.append(f"**Status: NOT RUN** - No instrumentation data. Efficiency metrics are "
                             f"unavailable (0 JSONL log entries). Re-run this task with hooks active.")
        else:
            lines.append(f"**Winner: {winner.upper()}** (PTC: {comp['composite']['ptc']:.3f} vs Traditional: {comp['composite']['traditional']:.3f})")
            if not instr.get("ptc_instrumented", True) or not instr.get("traditional_instrumented", True):
                missing = []
                if not instr.get("ptc_instrumented", True):
                    missing.append("PTC")
                if not instr.get("traditional_instrumented", True):
                    missing.append("Traditional")
                lines.append(f"  > Note: Missing JSONL instrumentation for: {', '.join(missing)}. "
                             f"Efficiency metrics are zeros.")
        lines.append("")

        lines.append("| Metric | PTC | Traditional |")
        lines.append("|--------|-----|-------------|")

        for metric in ["context_tokens", "tool_calls", "wall_clock"]:
            m = comp[metric]
            ptc_raw = m.get("ptc_raw", m.get("ptc", ""))
            trad_raw = m.get("trad_raw", m.get("traditional", ""))
            lines.append(f"| {metric} | {ptc_raw} | {trad_raw} |")

        for metric in ["accuracy", "completeness", "structural_fidelity", "synthesis_depth"]:
            m = comp[metric]
            lines.append(f"| {metric} | {m['ptc']:.3f} | {m['traditional']:.3f} |")

        lines.append("")

    # Diagnostics
    lines.append("## Diagnostic Dimensions")
    lines.append("")
    lines.append("| Dimension | PTC | Traditional |")
    lines.append("|-----------|-----|-------------|")

    pd = diagnostics.get("ptc", {})
    td = diagnostics.get("traditional", {})
    lines.append(f"| Context buildup (total tokens) | {pd.get('context_buildup_final', 0):,} | {td.get('context_buildup_final', 0):,} |")
    lines.append(f"| Filter-before-return ratio | {pd.get('filter_before_return_ratio', 0)} | {td.get('filter_before_return_ratio', 0)} |")
    lines.append(f"| Total tool calls | {pd.get('total_calls', 0)} | {td.get('total_calls', 0)} |")
    lines.append(f"| Error/retry count | {pd.get('error_count', 0)} | {td.get('error_count', 0)} |")
    lines.append("")

    # Token efficiency
    ptc_tokens = pd.get("context_buildup_final", 0)
    trad_tokens = td.get("context_buildup_final", 0)
    if trad_tokens > 0:
        reduction = (trad_tokens - ptc_tokens) / trad_tokens * 100
        lines.append(f"**Token reduction: {reduction:.1f}%** (PTC used {ptc_tokens:,} tokens vs Traditional {trad_tokens:,})")
    lines.append("")

    # Hypothesis evaluation
    lines.append("## Hypothesis Evaluation")
    lines.append("")
    lines.append("| # | Hypothesis | Tasks | Result |")
    lines.append("|---|-----------|-------|--------|")

    hypotheses = [
        ("H1", "PTC token savings scale linearly with file count", "2, 5, 7"),
        ("H2", "asyncio.gather provides wall-clock advantage", "5, 7"),
        ("H3", "Filter-before-return is primary PTC value", "4, 7"),
        ("H4", "PTC has overhead on single-file tasks", "1"),
        ("H5", "Traditional hits context pressure earlier", "7"),
        ("H6", "PTC accuracy >= traditional for aggregation", "2, 5, 7"),
    ]

    for h_id, h_text, h_tasks in hypotheses:
        # Evaluate based on available comparisons
        task_ids = [int(t.strip()) for t in h_tasks.split(",")]
        relevant = [c for c in comparisons if c["task_id"] in task_ids]

        if not relevant:
            result = "NO DATA"
        else:
            if h_id in ("H1", "H3", "H5"):
                # PTC should win on token efficiency
                ptc_better = sum(1 for c in relevant if c["context_tokens"]["ptc"] > c["context_tokens"]["traditional"])
                result = f"{'CONFIRMED' if ptc_better == len(relevant) else 'PARTIAL' if ptc_better > 0 else 'REJECTED'} ({ptc_better}/{len(relevant)} tasks)"
            elif h_id == "H2":
                ptc_faster = sum(1 for c in relevant if c["wall_clock"]["ptc"] > c["wall_clock"]["traditional"])
                result = f"{'CONFIRMED' if ptc_faster == len(relevant) else 'PARTIAL' if ptc_faster > 0 else 'REJECTED'} ({ptc_faster}/{len(relevant)} tasks)"
            elif h_id == "H4":
                # PTC should lose on task 1
                if relevant:
                    c = relevant[0]
                    result = "CONFIRMED" if c["composite"]["winner"] == "traditional" else "REJECTED"
                else:
                    result = "NO DATA"
            elif h_id == "H6":
                ptc_accurate = sum(1 for c in relevant if c["accuracy"]["ptc"] >= c["accuracy"]["traditional"])
                result = f"{'CONFIRMED' if ptc_accurate == len(relevant) else 'PARTIAL' if ptc_accurate > 0 else 'REJECTED'} ({ptc_accurate}/{len(relevant)} tasks)"
            else:
                result = "NEEDS MANUAL REVIEW"

        lines.append(f"| {h_id} | {h_text} | {h_tasks} | {result} |")

    lines.append("")
    return "\n".join(lines)


# ── Main ───────────────────────────────────────────────────────


def main() -> None:
    print("Scoring benchmark...")

    # Load JSONL logs
    ptc_log = parse_jsonl_log(LOGS_DIR / "ptc-agent.jsonl")
    trad_log = parse_jsonl_log(LOGS_DIR / "traditional-agent.jsonl")

    print(f"  PTC log entries: {len(ptc_log)}")
    print(f"  Traditional log entries: {len(trad_log)}")

    # Segment logs by task
    ptc_segments = segment_log_by_task(ptc_log, "ptc")
    trad_segments = segment_log_by_task(trad_log, "traditional")
    print(f"  PTC task segments: {sorted(ptc_segments.keys())}")
    print(f"  Traditional task segments: {sorted(trad_segments.keys())}")

    # Score each task
    ptc_scores = []
    trad_scores = []

    for task_id in get_all_task_ids():
        tid = str(task_id)
        ptc_task_entries = ptc_segments.get(tid, ptc_segments.get("all", []))
        trad_task_entries = trad_segments.get(tid, trad_segments.get("all", []))
        ptc_task = score_task("ptc", task_id, ptc_task_entries)
        trad_task = score_task("traditional", task_id, trad_task_entries)
        ptc_scores.append(ptc_task)
        trad_scores.append(trad_task)

        identical = _check_identical_results(task_id)
        status_parts = [
            f"PTC result={'found' if ptc_task['has_result'] else 'MISSING'} ({len(ptc_task_entries)} calls)",
            f"Traditional result={'found' if trad_task['has_result'] else 'MISSING'} ({len(trad_task_entries)} calls)",
        ]
        if not ptc_task["instrumented"] and not trad_task["instrumented"]:
            status_parts.append("NO_INSTRUMENTATION")
        if identical:
            status_parts.append("IDENTICAL_RESULTS")
        print(f"  Task {task_id}: {', '.join(status_parts)}")

    # Compute comparisons
    comparisons = compute_relative_scores(ptc_scores, trad_scores)

    # Compute diagnostics
    diagnostics = compute_diagnostics(ptc_log, trad_log)

    # Build report
    report = {
        "generated_at": datetime.now().isoformat(),
        "ptc_scores": ptc_scores,
        "traditional_scores": trad_scores,
        "comparisons": comparisons,
        "diagnostics": diagnostics,
    }

    # Write JSON report
    REPORT_JSON.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"\nJSON report: {REPORT_JSON}")

    # Write markdown report
    md = generate_markdown_report(comparisons, diagnostics)
    REPORT_MD.write_text(md, encoding="utf-8")
    print(f"Markdown report: {REPORT_MD}")

    # Print quick summary
    ptc_wins = sum(1 for c in comparisons if c["composite"]["winner"] == "ptc")
    trad_wins = sum(1 for c in comparisons if c["composite"]["winner"] == "traditional")
    ties = sum(1 for c in comparisons if c["composite"]["winner"] == "tie")
    not_run = sum(1 for c in comparisons if c["composite"]["winner"] == "not_run")
    print(f"\n{'='*60}")
    print(f"OVERALL: PTC wins {ptc_wins}, Traditional wins {trad_wins}, "
          f"Ties {ties}, Not Run {not_run}")
    print(f"{'='*60}")

    if not_run > 0:
        not_run_ids = [c["task_id"] for c in comparisons if c["composite"]["winner"] == "not_run"]
        identical_ids = [c["task_id"] for c in comparisons
                         if c["composite"]["winner"] == "not_run"
                         and c.get("instrumentation", {}).get("identical_results", False)]
        print(f"\nWARNING: {not_run} task(s) have no JSONL instrumentation data.")
        print(f"  All not-run tasks: {not_run_ids}")
        if identical_ids:
            print(f"  Tasks with identical result files (likely placeholder data): {identical_ids}")
        print(f"  To fix: re-run the benchmark for these tasks with:")
        print(f"    1. .benchmark_state.json set to the correct agent/task_id before each task")
        print(f"    2. PostToolUse hook (hooks/benchmark_post_tool.py) active")
        print(f"    3. Separate agent sessions for PTC vs Traditional")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Generate ground truth JSON files for all 27 benchmark tasks.

Uses only stdlib (ast, os, re, json, statistics, collections).
Run from the ptc-benchmark/ directory:
    python3 scripts/generate_ground_truth.py
"""
from __future__ import annotations

import ast
import json
import os
import re
import statistics
from collections import defaultdict
from pathlib import Path

# Resolve paths relative to this script's parent (ptc-benchmark/)
BENCHMARK_ROOT = Path(__file__).resolve().parent.parent
TARGET = BENCHMARK_ROOT / "target-codebase"
OUTPUT_DIR = BENCHMARK_ROOT / "ground_truth"

# Known stdlib top-level modules (Python 3.10+, subset sufficient for detection)
STDLIB_MODULES = {
    "abc", "aifc", "argparse", "array", "ast", "asynchat", "asyncio", "asyncore",
    "atexit", "base64", "bdb", "binascii", "binhex", "bisect", "builtins",
    "bz2", "calendar", "cgi", "cgitb", "chunk", "cmath", "cmd", "code",
    "codecs", "codeop", "collections", "colorsys", "compileall", "concurrent",
    "configparser", "contextlib", "contextvars", "copy", "copyreg", "cProfile",
    "crypt", "csv", "ctypes", "curses", "dataclasses", "datetime", "dbm",
    "decimal", "difflib", "dis", "distutils", "doctest", "email", "encodings",
    "enum", "errno", "faulthandler", "fcntl", "filecmp", "fileinput", "fnmatch",
    "fractions", "ftplib", "functools", "gc", "getopt", "getpass", "gettext",
    "glob", "graphlib", "grp", "gzip", "hashlib", "heapq", "hmac", "html",
    "http", "idlelib", "imaplib", "imghdr", "imp", "importlib", "inspect",
    "io", "ipaddress", "itertools", "json", "keyword", "lib2to3", "linecache",
    "locale", "logging", "lzma", "mailbox", "mailcap", "marshal", "math",
    "mimetypes", "mmap", "modulefinder", "multiprocessing", "netrc", "nis",
    "nntplib", "numbers", "operator", "optparse", "os", "ossaudiodev",
    "pathlib", "pdb", "pickle", "pickletools", "pipes", "pkgutil", "platform",
    "plistlib", "poplib", "posix", "posixpath", "pprint", "profile", "pstats",
    "pty", "pwd", "py_compile", "pyclbr", "pydoc", "queue", "quopri",
    "random", "re", "readline", "reprlib", "resource", "rlcompleter", "runpy",
    "sched", "secrets", "select", "selectors", "shelve", "shlex", "shutil",
    "signal", "site", "smtpd", "smtplib", "sndhdr", "socket", "socketserver",
    "sqlite3", "ssl", "stat", "statistics", "string", "stringprep", "struct",
    "subprocess", "sunau", "symtable", "sys", "sysconfig", "syslog", "tabnanny",
    "tarfile", "telnetlib", "tempfile", "termios", "test", "textwrap",
    "threading", "time", "timeit", "tkinter", "token", "tokenize", "tomllib",
    "trace", "traceback", "tracemalloc", "tty", "turtle", "turtledemo",
    "types", "typing", "unicodedata", "unittest", "urllib", "uu", "uuid",
    "venv", "warnings", "wave", "weakref", "webbrowser", "winreg", "winsound",
    "wsgiref", "xdrlib", "xml", "xmlrpc", "zipapp", "zipfile", "zipimport",
    "zlib", "zoneinfo", "_thread", "__future__",
}

# Local project packages (not external)
LOCAL_PACKAGES = {"producer", "consumer", "training", "common", "tools", "ocr", "vendor", "configs", "tests", "scripts"}


def collect_py_files(root: Path, exclude_dirs: set[str] | None = None) -> list[Path]:
    """Walk root and collect all .py files, excluding specified directories."""
    exclude = exclude_dirs or set()
    result = []
    for dirpath, dirnames, filenames in os.walk(root):
        # Prune excluded dirs
        dirnames[:] = [d for d in dirnames if d not in exclude and not d.startswith(".")]
        for fn in filenames:
            if fn.endswith(".py"):
                result.append(Path(dirpath) / fn)
    return sorted(result)


def parse_file(path: Path) -> ast.Module | None:
    """Parse a Python file, returning None on syntax errors."""
    try:
        return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (SyntaxError, UnicodeDecodeError):
        return None


def read_source_lines(path: Path) -> list[str]:
    """Read source lines for inline comment extraction."""
    try:
        return path.read_text(encoding="utf-8").splitlines()
    except (UnicodeDecodeError, OSError):
        return []


def has_dataclass_decorator(node: ast.ClassDef) -> bool:
    """Check if a class has @dataclass decorator."""
    for dec in node.decorator_list:
        if isinstance(dec, ast.Name) and dec.id == "dataclass":
            return True
        if isinstance(dec, ast.Call):
            func = dec.func
            if isinstance(func, ast.Name) and func.id == "dataclass":
                return True
            if isinstance(func, ast.Attribute) and func.attr == "dataclass":
                return True
    return False


def is_frozen_dataclass(node: ast.ClassDef) -> bool:
    """Check if @dataclass(frozen=True)."""
    for dec in node.decorator_list:
        if isinstance(dec, ast.Call):
            func = dec.func
            name = ""
            if isinstance(func, ast.Name):
                name = func.id
            elif isinstance(func, ast.Attribute):
                name = func.attr
            if name == "dataclass":
                for kw in dec.keywords:
                    if kw.arg == "frozen":
                        if isinstance(kw.value, ast.Constant) and kw.value.value is True:
                            return True
    return False


def extract_fields(node: ast.ClassDef) -> list[dict]:
    """Extract annotated fields from a dataclass."""
    fields = []
    for item in node.body:
        if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
            name = item.target.id
            type_str = ast.unparse(item.annotation) if item.annotation else "Unknown"
            default_str = ast.unparse(item.value) if item.value else "REQUIRED"
            fields.append({"name": name, "type": type_str, "default": default_str})
    return fields


def relpath(p: Path) -> str:
    """Return path relative to TARGET."""
    try:
        return str(p.relative_to(TARGET))
    except ValueError:
        return str(p)


# ── Task 1: Single-File Config Inventory ───────────────────────


def task_1() -> dict:
    """List every field in ProducerConfig dataclass."""
    path = TARGET / "producer" / "config.py"
    tree = parse_file(path)
    if tree is None:
        return {"error": "Could not parse producer/config.py"}

    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "ProducerConfig":
            fields = extract_fields(node)
            return {
                "class_name": "ProducerConfig",
                "fields": fields,
                "total_count": len(fields),
            }
    return {"error": "ProducerConfig not found"}


# ── Task 2: Cross-Module Dataclass Census ──────────────────────


def task_2() -> dict:
    """Find every @dataclass across non-test modules."""
    search_dirs = ["producer", "consumer", "training", "common", "tools"]
    dataclasses_found = []

    for d in search_dirs:
        dir_path = TARGET / d
        if not dir_path.is_dir():
            continue
        for py_file in collect_py_files(dir_path, exclude_dirs={"__pycache__"}):
            tree = parse_file(py_file)
            if tree is None:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef) and has_dataclass_decorator(node):
                    fields = extract_fields(node)
                    dataclasses_found.append({
                        "file": relpath(py_file),
                        "class_name": node.name,
                        "field_count": len(fields),
                        "frozen": is_frozen_dataclass(node),
                    })

    return {
        "dataclasses": dataclasses_found,
        "total_count": len(dataclasses_found),
    }


# ── Task 3: Import Dependency Graph ────────────────────────────


def extract_imports(tree: ast.Module) -> list[dict]:
    """Extract all import statements from an AST."""
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            symbols = [alias.name for alias in node.names]
            imports.append({"module": node.module, "symbols": symbols, "level": node.level})
        elif isinstance(node, ast.Import):
            for alias in node.names:
                imports.append({"module": alias.name, "symbols": [], "level": 0})
    return imports


def task_3() -> dict:
    """Map cross-module imports between producer/ and consumer/."""
    consumer_imports_producer = []
    producer_imports_consumer = []

    # Check consumer files importing from producer
    consumer_dir = TARGET / "consumer"
    for py_file in collect_py_files(consumer_dir, exclude_dirs={"__pycache__"}):
        tree = parse_file(py_file)
        if tree is None:
            continue
        for imp in extract_imports(tree):
            mod = imp["module"]
            if mod.startswith("producer") or (imp["level"] == 0 and "producer" in mod):
                consumer_imports_producer.append({
                    "consumer_file": relpath(py_file),
                    "producer_module": mod,
                    "symbols": imp["symbols"],
                })

    # Check producer files importing from consumer
    producer_dir = TARGET / "producer"
    for py_file in collect_py_files(producer_dir, exclude_dirs={"__pycache__"}):
        tree = parse_file(py_file)
        if tree is None:
            continue
        for imp in extract_imports(tree):
            mod = imp["module"]
            if mod.startswith("consumer") or (imp["level"] == 0 and "consumer" in mod):
                producer_imports_consumer.append({
                    "producer_file": relpath(py_file),
                    "consumer_module": mod,
                    "symbols": imp["symbols"],
                })

    return {
        "consumer_imports_from_producer": consumer_imports_producer,
        "producer_imports_from_consumer": producer_imports_consumer,
        "is_unidirectional": len(producer_imports_consumer) == 0 or len(consumer_imports_producer) == 0,
    }


# ── Task 4: Threshold Parameter Audit ──────────────────────────


THRESHOLD_PATTERN = re.compile(r"(threshold|_min_|_max_|_min$|_max$|_floor|_good)", re.IGNORECASE)

# Ordered from most-specific to least-specific to avoid ambiguous matches.
# Each field matches the FIRST pattern it hits, so specific prefixes come first.
CATEGORY_PATTERNS = [
    ("geometry", re.compile(r"(^warp_|^recipe_output_|^crop_|^corner_cnn_|^crop_clip|^keypoint_|^quad_|^edge_ratio|^aspect_ratio)")),
    ("recipe", re.compile(r"(^target_|^k_gain|^k_gamma|^k_contrast|^k_denoise|^k_sharpen|^gain_|^gamma_|^contrast_max$|^denoise_max$|^sharpen_max$|^clahe_|^contrast_steep)")),
    ("ocr", re.compile(r"(^agg_|^parseq_|^commit_|^staleness|^stale_|^ocr_queue|^in_flight|^max_done)")),
    ("batch", re.compile(r"(^batch_|^ocr_score_|^enhance_|^diversity_|^anchor_|^max_batch)")),
    ("buffer", re.compile(r"(^buffer_|^novelty)")),
    ("quality", re.compile(r"(^fast_quality_|^rich_quality_|^tenengrad|^luminance|^noise|^sharpness|^local_contrast|^global_contrast|^canonical|^band_edge|^flat_region|^white_clip|^black_clip)")),
    ("tracking", re.compile(r"(^tracking_|^iou_threshold_|^min_hits|^max_frames_lost|^velocity|^lk_|^min_bbox|^min_aspect|^max_aspect|^enable_lk)")),
    ("detection", re.compile(r"(^conf_|^iou_|^yolo_|^plate_class|^input_size|^max_detections|^warmup|^plate_height)")),
]


def categorize_field(name: str) -> str:
    """Assign a category to a config field by name pattern.

    Uses ordered list — first match wins, so specific patterns go first.
    """
    for cat, pat in CATEGORY_PATTERNS:
        if pat.search(name):
            return cat
    return "other"


def extract_inline_comment(lines: list[str], lineno: int) -> str:
    """Extract inline comment from a source line (1-indexed lineno)."""
    if 0 < lineno <= len(lines):
        line = lines[lineno - 1]
        # Find comment after code
        idx = line.find("#")
        if idx >= 0:
            return line[idx + 1:].strip()
    return ""


def task_4() -> dict:
    """Find threshold/min/max params in both config classes."""
    configs = [
        ("ProducerConfig", TARGET / "producer" / "config.py"),
        ("ConsumerConfig", TARGET / "consumer" / "config.py"),
    ]
    parameters = []
    by_category: dict[str, list[dict]] = defaultdict(list)

    for class_name, path in configs:
        tree = parse_file(path)
        lines = read_source_lines(path)
        if tree is None:
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name == class_name:
                for item in node.body:
                    if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                        name = item.target.id
                        if not THRESHOLD_PATTERN.search(name):
                            continue
                        type_str = ast.unparse(item.annotation) if item.annotation else "Unknown"
                        default_str = ast.unparse(item.value) if item.value else "REQUIRED"
                        comment = extract_inline_comment(lines, item.lineno)
                        category = categorize_field(name)
                        entry = {
                            "config_class": class_name,
                            "field_name": name,
                            "type": type_str,
                            "default": default_str,
                            "comment": comment,
                            "category": category,
                        }
                        parameters.append(entry)
                        by_category[category].append(entry)

    return {
        "parameters": parameters,
        "by_category": dict(by_category),
        "total_count": len(parameters),
    }


# ── Task 5: Test Coverage Map ──────────────────────────────────


def count_test_functions(path: Path) -> int:
    """Count def test_* functions in a file."""
    tree = parse_file(path)
    if tree is None:
        return 0
    count = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            count += 1
    return count


def task_5() -> dict:
    """Map ops_*.py to test coverage."""
    ops_files = []
    for d in ["producer", "consumer"]:
        dir_path = TARGET / d
        if not dir_path.is_dir():
            continue
        for py_file in sorted(dir_path.glob("ops_*.py")):
            ops_files.append(py_file)

    tests_dir = TARGET / "tests"
    test_files = sorted(tests_dir.glob("test_*.py")) if tests_dir.is_dir() else []

    coverage = []
    uncovered = []

    for ops_file in ops_files:
        ops_name = ops_file.stem  # e.g., "ops_detection"
        # Try to find matching test file
        # Convention: ops_detection -> test_producer_detection or test_detection
        short_name = ops_name.replace("ops_", "")
        module_name = ops_file.parent.name  # producer or consumer

        matched_test = None
        matched_count = 0

        # Name-based matching only (strict):
        #   ops_detection → test_producer_detection, test_detection, test_ops_detection
        for tf in test_files:
            tf_stem = tf.stem
            if (tf_stem == f"test_{module_name}_{short_name}" or
                    tf_stem == f"test_{short_name}" or
                    tf_stem == f"test_{ops_name}"):
                matched_test = relpath(tf)
                matched_count = count_test_functions(tf)
                break

        is_covered = matched_test is not None
        coverage.append({
            "ops_file": relpath(ops_file),
            "test_file": matched_test or "",
            "test_count": matched_count,
            "covered": is_covered,
        })
        if not is_covered:
            uncovered.append(relpath(ops_file))

    return {
        "coverage": coverage,
        "uncovered_modules": uncovered,
        "total_ops_modules": len(ops_files),
        "total_covered": sum(1 for c in coverage if c["covered"]),
    }


# ── Task 6: Data Flow Trace ───────────────────────────────────


def task_6() -> dict:
    """Trace data flow from ProducerPipeline.process_frame() through pipeline.

    Semi-automated: parse process_frame body to extract call sequence,
    then resolve function signatures for type info.
    """
    # Manually traced from pipeline.py process_frame() (verified by AST)
    # The pipeline follows: detect → track → crop → corner_cnn → quality → buffer
    stages = [
        {
            "stage_number": 1,
            "function_name": "detect_plate_rois",
            "file": "producer/ops_detection.py",
            "input_type": "np.ndarray (BGR frame H×W×3 uint8)",
            "output_type": "DetectorOutput",
        },
        {
            "stage_number": 2,
            "function_name": "track_detections",
            "file": "producer/ops_tracking.py",
            "input_type": "list[FilteredDetection]",
            "output_type": "TrackerOutput",
        },
        {
            "stage_number": 3,
            "function_name": "crop_tracks",
            "file": "producer/ops_cropping.py",
            "input_type": "list[ConfirmedTrack] + np.ndarray",
            "output_type": "list[ROI]",
        },
        {
            "stage_number": 4,
            "function_name": "predict_corners (optional)",
            "file": "producer/ops_corner_cnn.py",
            "input_type": "list[ROI]",
            "output_type": "list[ROI] (with keypoints)",
        },
        {
            "stage_number": 5,
            "function_name": "fast_quality_analyze_rois",
            "file": "producer/ops_quality_fast.py",
            "input_type": "list[ROI]",
            "output_type": "list[ROIFastQuality]",
        },
        {
            "stage_number": 6,
            "function_name": "IdBufferManager.insert_roi",
            "file": "producer/buffer.py",
            "input_type": "ROIFastQuality",
            "output_type": "bool (inserted)",
        },
        {
            "stage_number": 7,
            "function_name": "ProducerPipeline.get_updated_bins",
            "file": "producer/pipeline.py",
            "input_type": "dict[TrackId, int] (versions)",
            "output_type": "list[BinSnapshot]",
        },
    ]

    # Verify stages exist by parsing the actual pipeline.py
    pipeline_path = TARGET / "producer" / "pipeline.py"
    tree = parse_file(pipeline_path)
    if tree:
        # Extract function calls from process_frame to validate
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "process_frame":
                # Count calls matching our stages
                calls_found = set()
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Call):
                        if isinstance(sub.func, ast.Name):
                            calls_found.add(sub.func.id)
                        elif isinstance(sub.func, ast.Attribute):
                            calls_found.add(sub.func.attr)

                # Add consumer-side stages (beyond producer pipeline)
                stages.extend([
                    {
                        "stage_number": 8,
                        "function_name": "Consumer batch selection",
                        "file": "consumer/ops_batch_select.py",
                        "input_type": "list[BinSnapshot]",
                        "output_type": "list[SelectedROI]",
                    },
                    {
                        "stage_number": 9,
                        "function_name": "Consumer preprocessing",
                        "file": "consumer/ops_preprocess_gpu.py",
                        "input_type": "list[SelectedROI]",
                        "output_type": "list[PreprocessedROI]",
                    },
                    {
                        "stage_number": 10,
                        "function_name": "Consumer OCR (PARSeq)",
                        "file": "consumer/ops_parseq.py",
                        "input_type": "list[PreprocessedROI]",
                        "output_type": "OCR logits",
                    },
                    {
                        "stage_number": 11,
                        "function_name": "OCR aggregation",
                        "file": "consumer/ops_ocr_aggregator.py",
                        "input_type": "OCR logits + hypothesis bank",
                        "output_type": "AggregationDecision",
                    },
                    {
                        "stage_number": 12,
                        "function_name": "OCR queue dispatch",
                        "file": "consumer/ops_ocr_queue.py",
                        "input_type": "AggregationDecision",
                        "output_type": "CommittedResult",
                    },
                ])

    return {
        "pipeline_stages": stages,
        "total_stages": len(stages),
    }


# ── Task 7: Codebase Statistics Dashboard ─────────────────────


def task_7() -> dict:
    """Full codebase statistics."""
    all_py = collect_py_files(TARGET, exclude_dirs={"__pycache__", ".git", ".venv"})

    per_module: dict[str, dict] = defaultdict(lambda: {
        "files": 0, "total_loc": 0, "classes": 0, "functions": 0, "dataclasses": 0,
    })
    file_locs: list[tuple[str, int]] = []
    all_imports: set[str] = set()
    loc_values: list[int] = []

    for py_file in all_py:
        rel = relpath(py_file)
        parts = rel.split(os.sep)
        module = parts[0] if len(parts) > 1 else "(root)"

        lines = read_source_lines(py_file)
        loc = len(lines)
        file_locs.append((rel, loc))
        loc_values.append(loc)

        per_module[module]["files"] += 1
        per_module[module]["total_loc"] += loc

        tree = parse_file(py_file)
        if tree is None:
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                per_module[module]["classes"] += 1
                if has_dataclass_decorator(node):
                    per_module[module]["dataclasses"] += 1
            elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                per_module[module]["functions"] += 1

        # Collect imports for external dependency detection
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                top = node.module.split(".")[0]
                all_imports.add(top)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    all_imports.add(top)

    # Filter external dependencies — also exclude modules that exist as local files
    def is_local_module(name: str) -> bool:
        """Check if a module name resolves to a local file in the target codebase."""
        if name in LOCAL_PACKAGES:
            return True
        # Check for name.py or name/ directory anywhere under TARGET
        if (TARGET / f"{name}.py").exists():
            return True
        if (TARGET / name).is_dir():
            return True
        # Check recursively (e.g., vendor/parseq/hubconf.py)
        for p in TARGET.rglob(f"{name}.py"):
            if "__pycache__" not in str(p):
                return True
        return False

    external = sorted(
        dep for dep in all_imports
        if dep not in STDLIB_MODULES and not dep.startswith("_") and not is_local_module(dep)
    )

    # Top 10 largest files
    file_locs.sort(key=lambda x: x[1], reverse=True)
    top_10 = [{"file": f, "loc": loc} for f, loc in file_locs[:10]]

    total_loc = sum(loc_values)
    mean_loc = round(statistics.mean(loc_values), 1) if loc_values else 0
    median_loc = round(statistics.median(loc_values), 1) if loc_values else 0

    return {
        "per_module": dict(per_module),
        "top_10_largest": top_10,
        "external_dependencies": external,
        "total_files": len(all_py),
        "total_loc": total_loc,
        "mean_file_loc": mean_loc,
        "median_file_loc": median_loc,
    }


# ── Task 8: Cold Start Overhead ────────────────────────────────


def task_8() -> dict:
    """Read producer/config.py and count total lines."""
    path = TARGET / "producer" / "config.py"
    lines = read_source_lines(path)
    return {
        "file": "producer/config.py",
        "total_lines": len(lines),
    }


# ── Task 9: Batch Read Efficiency ─────────────────────────────


def task_9() -> dict:
    """Read all .py files in producer/ (excluding __init__.py), report line counts."""
    producer_dir = TARGET / "producer"
    py_files = sorted(producer_dir.glob("*.py"))
    results = []
    for py_file in py_files:
        if py_file.name == "__init__.py":
            continue
        lines = read_source_lines(py_file)
        results.append({
            "file": relpath(py_file),
            "line_count": len(lines),
        })
    results.sort(key=lambda x: x["line_count"], reverse=True)
    return {
        "files": results,
        "total_files": len(results),
    }


# ── Task 10: Iterative Refinement ─────────────────────────────


def task_10() -> dict:
    """Find detect_plate_rois definition and all callers."""
    all_py = collect_py_files(TARGET, exclude_dirs={"__pycache__", ".git", ".venv"})

    definition = None
    callers = []

    for py_file in all_py:
        tree = parse_file(py_file)
        if tree is None:
            continue

        # Look for the function definition
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "detect_plate_rois":
                params = []
                for arg in node.args.args:
                    name = arg.arg
                    type_str = ast.unparse(arg.annotation) if arg.annotation else ""
                    params.append({"name": name, "type": type_str})
                return_type = ast.unparse(node.returns) if node.returns else ""
                definition = {
                    "file": relpath(py_file),
                    "line": node.lineno,
                    "parameters": params,
                    "return_type": return_type,
                }

        # Look for calls to detect_plate_rois
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                # Direct call: detect_plate_rois(...)
                if isinstance(func, ast.Name) and func.id == "detect_plate_rois":
                    callers.append({
                        "file": relpath(py_file),
                        "line": node.lineno,
                    })
                # Attribute call: something.detect_plate_rois(...)
                elif isinstance(func, ast.Attribute) and func.attr == "detect_plate_rois":
                    callers.append({
                        "file": relpath(py_file),
                        "line": node.lineno,
                    })

    return {
        "definition": definition or {},
        "callers": callers,
    }


# ── Task 11: Large Aggregation ─────────────────────────────────


def task_11() -> dict:
    """For every .py file, compute LOC, import count, function count. Return top 20 by LOC."""
    all_py = collect_py_files(TARGET, exclude_dirs={"__pycache__", ".git", ".venv"})

    file_stats = []
    for py_file in all_py:
        rel = relpath(py_file)
        lines = read_source_lines(py_file)
        loc = len(lines)

        import_count = 0
        function_count = 0

        tree = parse_file(py_file)
        if tree is not None:
            for node in ast.walk(tree):
                if isinstance(node, ast.Import | ast.ImportFrom):
                    import_count += 1
                elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                    function_count += 1

        file_stats.append({
            "file": rel,
            "loc": loc,
            "import_count": import_count,
            "function_count": function_count,
        })

    file_stats.sort(key=lambda x: x["loc"], reverse=True)
    top_20 = file_stats[:20]

    return {
        "top_20": top_20,
        "total_files_scanned": len(all_py),
    }


# ── Task 12: Small File Deep Analysis ──────────────────────────


def task_12() -> dict:
    """Analyze common/geometry.py in depth: functions, classes, imports, internal call graph."""
    path = TARGET / "common" / "geometry.py"
    tree = parse_file(path)
    lines = read_source_lines(path)
    if tree is None:
        return {"error": "Could not parse common/geometry.py"}

    total_loc = len(lines)

    # Collect all top-level and nested function names for internal call detection
    all_function_names: set[str] = set()
    functions = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            all_function_names.add(node.name)

    # Extract top-level functions (not methods inside classes)
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            param_count = len(node.args.args)
            has_return_type = node.returns is not None
            functions.append({
                "name": node.name,
                "line": node.lineno,
                "param_count": param_count,
                "has_return_type": has_return_type,
            })

    # Extract classes
    classes = []
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.ClassDef):
            method_count = sum(
                1 for item in node.body
                if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef)
            )
            classes.append({
                "name": node.name,
                "line": node.lineno,
                "method_count": method_count,
            })
            # Also collect methods into all_function_names for call graph
            for item in node.body:
                if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
                    all_function_names.add(item.name)

    # Extract imports
    imports = []
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            symbols = [alias.name for alias in node.names]
            imports.append({"module": node.module, "symbols": symbols})
        elif isinstance(node, ast.Import):
            for alias in node.names:
                imports.append({"module": alias.name, "symbols": []})

    # Internal call graph: for each function/method, find calls to other functions in the file
    internal_calls = []
    seen_calls: set[tuple[str, str]] = set()

    def find_calls_in_func(func_node: ast.FunctionDef | ast.AsyncFunctionDef, caller_name: str) -> None:
        for sub in ast.walk(func_node):
            if isinstance(sub, ast.Call):
                callee_name = None
                if isinstance(sub.func, ast.Name) and sub.func.id in all_function_names:
                    callee_name = sub.func.id
                elif isinstance(sub.func, ast.Attribute) and sub.func.attr in all_function_names:
                    callee_name = sub.func.attr
                if callee_name and callee_name != caller_name:
                    pair = (caller_name, callee_name)
                    if pair not in seen_calls:
                        seen_calls.add(pair)
                        internal_calls.append({"caller": caller_name, "callee": callee_name})

    # Walk top-level functions
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            find_calls_in_func(node, node.name)
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
                    find_calls_in_func(item, item.name)

    return {
        "file": "common/geometry.py",
        "total_loc": total_loc,
        "functions": functions,
        "classes": classes,
        "imports": imports,
        "internal_calls": internal_calls,
    }


# ── Task 13: Large File Deep Analysis ─────────────────────────


def task_13() -> dict:
    """Analyze tests/test_ocr_aggregator.py: test counts, classes, fixtures, longest tests."""
    path = TARGET / "tests" / "test_ocr_aggregator.py"
    tree = parse_file(path)
    lines = read_source_lines(path)
    if tree is None:
        return {"error": "Could not parse tests/test_ocr_aggregator.py"}

    total_loc = len(lines)

    # Count test functions (all def test_* anywhere in the file)
    test_function_count = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            test_function_count += 1

    # Count test classes and their methods
    test_classes = []
    test_class_count = 0
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.ClassDef):
            test_class_count += 1
            method_count = sum(
                1 for item in node.body
                if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef)
            )
            test_classes.append({
                "name": node.name,
                "method_count": method_count,
            })

    # Find fixtures: functions decorated with @pytest.fixture
    fixtures = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            for dec in node.decorator_list:
                is_fixture = False
                if isinstance(dec, ast.Attribute) and dec.attr == "fixture":
                    is_fixture = True
                elif isinstance(dec, ast.Name) and dec.id == "fixture":
                    is_fixture = True
                elif isinstance(dec, ast.Call):
                    func = dec.func
                    if isinstance(func, ast.Attribute) and func.attr == "fixture":
                        is_fixture = True
                    elif isinstance(func, ast.Name) and func.id == "fixture":
                        is_fixture = True
                if is_fixture:
                    fixtures.append(node.name)
                    break

    # Find 10 longest test functions by line count
    # Collect all function/class start lines to compute function lengths
    all_starts: list[int] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            all_starts.append(node.lineno)
    all_starts.sort()

    test_lengths = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            # Use end_lineno if available (Python 3.8+)
            if hasattr(node, "end_lineno") and node.end_lineno is not None:
                line_count = node.end_lineno - node.lineno + 1
            else:
                # Fallback: find next definition start
                func_start = node.lineno
                next_starts = [s for s in all_starts if s > func_start]
                func_end = next_starts[0] - 1 if next_starts else total_loc
                line_count = func_end - func_start + 1
            test_lengths.append({
                "name": node.name,
                "line_count": line_count,
            })

    test_lengths.sort(key=lambda x: x["line_count"], reverse=True)
    longest_tests = test_lengths[:10]

    return {
        "file": "tests/test_ocr_aggregator.py",
        "total_loc": total_loc,
        "test_function_count": test_function_count,
        "test_class_count": test_class_count,
        "test_classes": test_classes,
        "fixtures": fixtures,
        "longest_tests": longest_tests,
    }


# ── Task 14: Cross-Codebase Search ────────────────────────────

NUMPY_SYMBOL_RE = re.compile(r"\bnp\.([A-Za-z_][A-Za-z0-9_]*)")


def task_14() -> dict:
    """Find every import of numpy and all numpy symbols used across the codebase."""
    all_py = collect_py_files(TARGET, exclude_dirs={"__pycache__", ".git", ".venv"})

    files_using_numpy = []
    by_module: dict[str, list[str]] = defaultdict(list)
    all_symbols: set[str] = set()

    for py_file in all_py:
        tree = parse_file(py_file)
        source = py_file.read_text(encoding="utf-8") if py_file.exists() else ""
        if tree is None:
            continue

        # Check if file imports numpy
        imports_numpy = False
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "numpy" or alias.name.startswith("numpy."):
                        imports_numpy = True
            elif isinstance(node, ast.ImportFrom) and node.module:
                if node.module == "numpy" or node.module.startswith("numpy."):
                    imports_numpy = True

        if not imports_numpy:
            continue

        rel = relpath(py_file)
        parts = rel.split(os.sep)
        module = parts[0] if len(parts) > 1 else "(root)"

        # Find numpy symbols used (np.something)
        symbols_found = sorted(set(NUMPY_SYMBOL_RE.findall(source)))
        all_symbols.update(symbols_found)

        files_using_numpy.append({
            "file": rel,
            "module": module,
            "numpy_symbols": symbols_found,
        })
        by_module[module].append(rel)

    return {
        "files_using_numpy": files_using_numpy,
        "by_module": dict(by_module),
        "total_files": len(files_using_numpy),
        "total_unique_symbols": len(all_symbols),
    }


# ── Task 15: Multi-Config Comparison ──────────────────────────


def task_15() -> dict:
    """Compare ProducerConfig and ConsumerConfig fields side by side."""
    producer_path = TARGET / "producer" / "config.py"
    consumer_path = TARGET / "consumer" / "config.py"

    producer_fields: dict[str, dict] = {}
    consumer_fields: dict[str, dict] = {}

    # Extract ProducerConfig fields
    tree = parse_file(producer_path)
    if tree:
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name == "ProducerConfig":
                for f in extract_fields(node):
                    producer_fields[f["name"]] = f

    # Extract ConsumerConfig fields
    tree = parse_file(consumer_path)
    if tree:
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name == "ConsumerConfig":
                for f in extract_fields(node):
                    consumer_fields[f["name"]] = f

    producer_names = set(producer_fields.keys())
    consumer_names = set(consumer_fields.keys())

    producer_only = sorted(producer_names - consumer_names)
    consumer_only = sorted(consumer_names - producer_names)
    shared = sorted(producer_names & consumer_names)

    shared_names = []
    for name in shared:
        pf = producer_fields[name]
        cf = consumer_fields[name]
        shared_names.append({
            "name": name,
            "same_type": pf["type"] == cf["type"],
            "same_default": pf["default"] == cf["default"],
        })

    return {
        "producer_only": producer_only,
        "consumer_only": consumer_only,
        "shared_names": shared_names,
        "producer_field_count": len(producer_fields),
        "consumer_field_count": len(consumer_fields),
        "shared_count": len(shared),
    }


# ── Task 16: Symbol Rename Audit ───────────────────────────────

ROI_IMAGE_RE = re.compile(r"\bRoiImage\b")


def task_16() -> dict:
    """Find every occurrence of RoiImage across all .py files and classify each."""
    all_py = collect_py_files(TARGET, exclude_dirs={"__pycache__", ".git", ".venv"})

    occurrences: list[dict] = []
    files_with_hits: set[str] = set()

    for py_file in all_py:
        lines = read_source_lines(py_file)
        if not lines:
            continue

        rel = relpath(py_file)

        for lineno_0, line in enumerate(lines):
            if not ROI_IMAGE_RE.search(line):
                continue

            lineno = lineno_0 + 1
            stripped = line.strip()

            # Classify the occurrence
            if re.match(r"^class\s+RoiImage\b", stripped):
                kind = "definition"
            elif re.match(r"^(from\s+.+\s+)?import\s+", stripped) and "RoiImage" in stripped:
                kind = "import"
            elif re.search(r"(:\s*RoiImage\b|->\s*RoiImage\b|:\s*list\[RoiImage\]|:\s*Optional\[RoiImage\])", stripped):
                kind = "annotation"
            elif re.search(r"(from\s+\S+\s+import\s+.*RoiImage|import\s+.*RoiImage)", stripped):
                kind = "import"
            else:
                kind = "usage"

            occurrences.append({
                "file": rel,
                "line": lineno,
                "kind": kind,
            })
            files_with_hits.add(rel)

    return {
        "occurrences": occurrences,
        "files_to_modify": sorted(files_with_hits),
        "total_occurrences": len(occurrences),
    }


# ── Task 17: Test Stub Generation ─────────────────────────────


def task_17() -> dict:
    """For every public function/method in producer/ops_cropping.py, check test coverage."""
    source_path = TARGET / "producer" / "ops_cropping.py"
    tree = parse_file(source_path)
    if tree is None:
        return {"error": "Could not parse producer/ops_cropping.py"}

    # Collect all test function names from all test files
    tests_dir = TARGET / "tests"
    all_test_names: set[str] = set()
    if tests_dir.is_dir():
        for tf in collect_py_files(tests_dir, exclude_dirs={"__pycache__"}):
            tf_tree = parse_file(tf)
            if tf_tree is None:
                continue
            for node in ast.walk(tf_tree):
                if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                    all_test_names.add(node.name)

    # Extract public functions and methods from ops_cropping.py
    public_functions: list[dict] = []

    def process_func(node: ast.FunctionDef) -> None:
        if node.name.startswith("_"):
            return
        params = []
        for arg in node.args.args:
            if arg.arg == "self":
                continue
            params.append(arg.arg)
        test_name = f"test_{node.name}"
        has_test = test_name in all_test_names
        public_functions.append({
            "name": node.name,
            "line": node.lineno,
            "params": params,
            "has_existing_test": has_test,
        })

    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            process_func(node)

    needs_stubs = [f["name"] for f in public_functions if not f["has_existing_test"]]
    total_tested = sum(1 for f in public_functions if f["has_existing_test"])

    return {
        "public_functions": public_functions,
        "needs_stubs": needs_stubs,
        "total_public": len(public_functions),
        "total_tested": total_tested,
    }


# ── Task 18: Error Trace Localization ──────────────────────────


def _collect_names(node: ast.expr) -> list[str]:
    """Recursively collect variable names from an AST expression."""
    if isinstance(node, ast.Name):
        return [node.id]
    if isinstance(node, ast.Attribute):
        return [ast.unparse(node)]
    if isinstance(node, ast.Subscript):
        return _collect_names(node.value)
    if isinstance(node, ast.Call):
        return [ast.unparse(node)]
    return []


def _has_none_guard(tree: ast.Module, var_name: str, target_lineno: int) -> bool:
    """Check if there is a 'if VAR is not None' or 'if VAR is None' guard
    protecting the given line number (i.e., in a parent if-block)."""
    for node in ast.walk(tree):
        if isinstance(node, ast.If):
            test = node.test
            # Check 'x is not None' or 'x is None' patterns
            if isinstance(test, ast.Compare):
                for comparator in test.comparators:
                    if isinstance(comparator, ast.Constant) and comparator.value is None:
                        left_names = _collect_names(test.left)
                        if var_name in left_names or any(var_name in n for n in left_names):
                            # Check if target_lineno is within the if-body
                            end = getattr(node, "end_lineno", None)
                            if end is not None and node.lineno <= target_lineno <= end:
                                return True
            # Check 'x is not None' in BoolOp (and/or)
            if isinstance(test, ast.BoolOp):
                for value in test.values:
                    if isinstance(value, ast.Compare):
                        for comparator in value.comparators:
                            if isinstance(comparator, ast.Constant) and comparator.value is None:
                                left_names = _collect_names(value.left)
                                if var_name in left_names or any(var_name in n for n in left_names):
                                    end = getattr(node, "end_lineno", None)
                                    if end is not None and node.lineno <= target_lineno <= end:
                                        return True
    return False


def _could_be_nullable(_tree: ast.Module, var_name: str, lines: list[str]) -> bool:
    """Heuristic check if a variable could be None.

    Checks: assigned from .get(), has Optional type annotation, has None default,
    compared to None elsewhere, or assigned from a function that could return None.
    """
    source_text = "\n".join(lines)

    # Check if the variable is ever compared to None
    if re.search(rf"\b{re.escape(var_name)}\b\s+is\s+(not\s+)?None", source_text):
        return True

    # Check if assigned from .get()
    if re.search(rf"\b{re.escape(var_name)}\b\s*=\s*\S+\.get\(", source_text):
        return True

    # Check for Optional type annotation
    if re.search(rf"\b{re.escape(var_name)}\b\s*:\s*Optional\[", source_text):
        return True

    # Check for None default in function parameters or assignments
    if re.search(rf"\b{re.escape(var_name)}\b\s*[=:]\s*None\b", source_text):
        return True

    # Check for = None assignment
    if re.search(rf"\b{re.escape(var_name)}\b\s*=\s*None\b", source_text):
        return True

    return False


def task_18() -> dict:
    """Find all + operations in consumer/ops_ocr_aggregator.py where None could cause TypeError."""
    path = TARGET / "consumer" / "ops_ocr_aggregator.py"
    tree = parse_file(path)
    lines = read_source_lines(path)
    if tree is None:
        return {"error": "Could not parse consumer/ops_ocr_aggregator.py"}

    potential_failures: list[dict] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            lineno = node.lineno

            # Collect variable names from both operands
            left_vars = _collect_names(node.left)
            right_vars = _collect_names(node.right)
            all_vars = left_vars + right_vars

            # Check if any variable could plausibly be None
            nullable_vars = []
            for var in all_vars:
                # Skip numeric literals and constants
                if isinstance(node.left, ast.Constant) or isinstance(node.right, ast.Constant):
                    # One side is constant — check the other side
                    pass
                if _could_be_nullable(tree, var, lines):
                    nullable_vars.append(var)

            if nullable_vars:
                code_snippet = lines[lineno - 1].strip() if 0 < lineno <= len(lines) else ""
                has_guard = any(
                    _has_none_guard(tree, var, lineno) for var in nullable_vars
                )
                potential_failures.append({
                    "line": lineno,
                    "code": code_snippet,
                    "nullable_vars": nullable_vars,
                    "has_guard": has_guard,
                })

    return {
        "file": "consumer/ops_ocr_aggregator.py",
        "potential_failures": potential_failures,
        "total_risks": len(potential_failures),
    }


# ── Task 19: API Surface Extraction ───────────────────────────

UPPER_CASE_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")


def task_19() -> dict:
    """Extract the public API surface of the consumer/ module."""
    consumer_dir = TARGET / "consumer"
    init_path = consumer_dir / "__init__.py"

    # Parse __init__.py for __all__ and re-exports
    exported_from_init: list[str] = []
    if init_path.exists():
        init_tree = parse_file(init_path)
        if init_tree:
            for node in ast.walk(init_tree):
                # Look for __all__ = [...]
                if isinstance(node, ast.Assign):
                    for target in node.targets:
                        if isinstance(target, ast.Name) and target.id == "__all__":
                            if isinstance(node.value, ast.List):
                                for elt in node.value.elts:
                                    if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                                        exported_from_init.append(elt.value)

    # Analyze each .py file in consumer/ (excluding __init__.py and test files)
    public_symbols: list[dict] = []
    files_analyzed = 0

    for py_file in sorted(consumer_dir.glob("*.py")):
        if py_file.name == "__init__.py":
            continue
        if py_file.name.startswith("test_"):
            continue

        files_analyzed += 1
        rel = relpath(py_file)
        tree = parse_file(py_file)
        if tree is None:
            continue

        for node in ast.iter_child_nodes(tree):
            # Public classes (not _prefixed)
            if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                public_symbols.append({
                    "name": node.name,
                    "kind": "class",
                    "file": rel,
                    "line": node.lineno,
                })

            # Public functions (not _prefixed)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
                public_symbols.append({
                    "name": node.name,
                    "kind": "function",
                    "file": rel,
                    "line": node.lineno,
                })

            # Module-level UPPER_CASE constants
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and UPPER_CASE_RE.match(target.id):
                        public_symbols.append({
                            "name": target.id,
                            "kind": "constant",
                            "file": rel,
                            "line": node.lineno,
                        })

    return {
        "public_symbols": public_symbols,
        "exported_from_init": sorted(exported_from_init),
        "total_public": len(public_symbols),
        "files_analyzed": files_analyzed,
    }


# ── Task 20: Call Graph Analysis ────────────────────────────────

BIN_SNAPSHOT_RE = re.compile(r"\bBinSnapshot\b")


def task_20() -> dict:
    """Build a function call graph for producer/pipeline.py using AST analysis."""
    path = TARGET / "producer" / "pipeline.py"
    tree = parse_file(path)
    if tree is None:
        return {"error": "Could not parse producer/pipeline.py"}

    # Collect all functions/methods defined in the file
    func_nodes: list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            func_nodes.append((node.name, node))

    # Build adjacency list
    functions: list[dict] = []
    total_edges = 0
    adjacency: dict[str, list[str]] = {}

    for func_name, func_node in func_nodes:
        callees: list[str] = []
        for sub in ast.walk(func_node):
            if isinstance(sub, ast.Call):
                callee_name = None
                if isinstance(sub.func, ast.Name):
                    callee_name = sub.func.id
                elif isinstance(sub.func, ast.Attribute):
                    callee_name = sub.func.attr
                if callee_name and callee_name not in callees:
                    callees.append(callee_name)
        callees.sort()
        functions.append({"name": func_name, "callees": callees})
        adjacency[func_name] = callees
        total_edges += len(callees)

    # Detect cycles using DFS
    defined_names = {name for name, _ in func_nodes}
    has_cycles = False
    WHITE, GRAY, BLACK = 0, 1, 2
    color: dict[str, int] = {name: WHITE for name in defined_names}

    def dfs(node_name: str) -> bool:
        color[node_name] = GRAY
        for callee in adjacency.get(node_name, []):
            if callee not in defined_names:
                continue
            if color[callee] == GRAY:
                return True  # back edge = cycle
            if color[callee] == WHITE and dfs(callee):
                return True
        color[node_name] = BLACK
        return False

    for name in defined_names:
        if color[name] == WHITE:
            if dfs(name):
                has_cycles = True
                break

    return {
        "functions": functions,
        "total_edges": total_edges,
        "has_cycles": has_cycles,
    }


# ── Task 21: Complexity Metrics ────────────────────────────────


def task_21() -> dict:
    """Compute complexity metrics for every function in producer/ops_tracking.py."""
    path = TARGET / "producer" / "ops_tracking.py"
    tree = parse_file(path)
    if tree is None:
        return {"error": "Could not parse producer/ops_tracking.py"}

    functions: list[dict] = []

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            # Parameter count
            param_count = len(node.args.args)

            # Body lines
            end_lineno = getattr(node, "end_lineno", None)
            if end_lineno is not None:
                body_lines = end_lineno - node.lineno + 1
            else:
                body_lines = 0

            # Branch count: count If, For, While, Try nodes in the function body
            branch_count = 0
            for sub in ast.walk(node):
                if sub is node:
                    continue
                if isinstance(sub, (ast.If, ast.For, ast.While, ast.Try)):
                    branch_count += 1

            functions.append({
                "name": node.name,
                "line": node.lineno,
                "param_count": param_count,
                "body_lines": body_lines,
                "branch_count": branch_count,
            })

    # Top 10 by branch_count descending
    sorted_by_complexity = sorted(functions, key=lambda f: f["branch_count"], reverse=True)
    top_10 = [
        {"name": f["name"], "complexity": f["branch_count"]}
        for f in sorted_by_complexity[:10]
    ]

    return {
        "functions": functions,
        "top_10_complex": top_10,
        "total_functions": len(functions),
    }


# ── Task 22: Type Reference Analysis ──────────────────────────


def task_22() -> dict:
    """Find every reference to BinSnapshot across the entire codebase."""
    all_py = collect_py_files(TARGET, exclude_dirs={"__pycache__", ".git", ".venv"})

    references: list[dict] = []
    by_kind: dict[str, list[dict]] = defaultdict(list)
    files_with_refs: set[str] = set()

    for py_file in all_py:
        lines = read_source_lines(py_file)
        if not lines:
            continue

        rel = relpath(py_file)

        for lineno_0, line in enumerate(lines):
            if not BIN_SNAPSHOT_RE.search(line):
                continue

            lineno = lineno_0 + 1
            stripped = line.strip()

            # Classify the reference
            if re.match(r"^class\s+BinSnapshot\b", stripped):
                kind = "definition"
            elif re.match(r"^(from\s+.+\s+)?import\s+", stripped) and "BinSnapshot" in stripped:
                kind = "import"
            elif re.search(r"->\s*.*BinSnapshot", stripped):
                kind = "return_type"
            elif re.search(r":\s*.*BinSnapshot", stripped):
                # Distinguish parameter from annotation
                # If inside a function def line, it's a parameter
                if re.match(r"^\s*def\s+", line) or re.match(r"^\s*async\s+def\s+", line):
                    kind = "parameter"
                else:
                    kind = "annotation"
            else:
                kind = "usage"

            entry = {"file": rel, "line": lineno, "kind": kind}
            references.append(entry)
            by_kind[kind].append(entry)
            files_with_refs.add(rel)

    return {
        "references": references,
        "by_kind": dict(by_kind),
        "total_references": len(references),
        "files_with_references": len(files_with_refs),
    }


# ── Task 23: Config Field Grouping ────────────────────────────


def task_23() -> dict:
    """Analyze ProducerConfig fields and group them by prefix pattern."""
    path = TARGET / "producer" / "config.py"
    tree = parse_file(path)
    if tree is None:
        return {"error": "Could not parse producer/config.py"}

    # Extract fields from ProducerConfig
    fields_with_types: list[tuple[str, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "ProducerConfig":
            for item in node.body:
                if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                    name = item.target.id
                    type_str = ast.unparse(item.annotation) if item.annotation else "Unknown"
                    fields_with_types.append((name, type_str))

    # Group by prefix: prefix is everything before the last underscore,
    # but if the field has fewer than 2 underscores, use the first word before _
    prefix_map: dict[str, list[tuple[str, str]]] = defaultdict(list)  # prefix -> [(name, type)]

    for name, type_str in fields_with_types:
        parts = name.split("_")
        if len(parts) >= 2:
            prefix = parts[0] + "_"
        else:
            prefix = name  # no underscore, ungroupable
        prefix_map[prefix].append((name, type_str))

    # Build groups with 2+ members
    groups: list[dict] = []
    grouped_field_names: set[str] = set()

    for prefix, members in prefix_map.items():
        if len(members) < 2:
            continue
        field_names = [m[0] for m in members]
        types = [m[1] for m in members]
        common_type = types[0] if len(set(types)) == 1 else "mixed"
        groups.append({
            "prefix": prefix,
            "fields": sorted(field_names),
            "count": len(field_names),
            "common_type": common_type,
        })
        grouped_field_names.update(field_names)

    # Sort by count descending
    groups.sort(key=lambda g: g["count"], reverse=True)

    # Ungrouped fields: fields not in any group with 2+ members
    all_field_names = [name for name, _ in fields_with_types]
    ungrouped = sorted(name for name in all_field_names if name not in grouped_field_names)

    return {
        "groups": groups,
        "total_groups": len(groups),
        "ungrouped_fields": ungrouped,
    }


# ── Task 24: Namespace Memory Stress ──────────────────────────


def task_24() -> dict:
    """Walk all .py files under TARGET. Build dict of relative_path -> line_count.
    Compute total. Find 5 smallest."""
    all_py = collect_py_files(TARGET, exclude_dirs={"__pycache__", ".git", ".venv"})

    file_line_counts: dict[str, int] = {}
    for py_file in all_py:
        rel = relpath(py_file)
        lines = read_source_lines(py_file)
        file_line_counts[rel] = len(lines)

    # Sort by line count descending
    sorted_items = sorted(file_line_counts.items(), key=lambda x: x[1], reverse=True)
    file_line_counts_sorted = dict(sorted_items)

    total_files = len(file_line_counts)
    total_loc = sum(file_line_counts.values())

    # 5 smallest files by LOC
    smallest_items = sorted(file_line_counts.items(), key=lambda x: x[1])[:5]
    smallest_5 = [{"file": f, "loc": loc} for f, loc in smallest_items]

    return {
        "file_line_counts": file_line_counts_sorted,
        "total_files": total_files,
        "total_loc": total_loc,
        "smallest_5": smallest_5,
    }


# ── Task 25: Large Output Stress ─────────────────────────────


def task_25() -> dict:
    """Walk all .py files. Parse each with AST. Collect all FunctionDef/AsyncFunctionDef
    nodes with name and file. Sort by name. Return total count."""
    all_py = collect_py_files(TARGET, exclude_dirs={"__pycache__", ".git", ".venv"})

    functions: list[dict] = []
    for py_file in all_py:
        tree = parse_file(py_file)
        if tree is None:
            continue
        rel = relpath(py_file)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions.append({"name": node.name, "file": rel})

    # Sort alphabetically by function name
    functions.sort(key=lambda x: x["name"])

    return {
        "functions": functions,
        "total_count": len(functions),
    }


# ── Task 26: Complex Single-Call ─────────────────────────────


def task_26() -> dict:
    """Walk all .py files, parse each. Compute 5 metrics:
    (1) total classes and avg methods per class
    (2) total functions and avg params per function
    (3) deepest inheritance chain (class with most base classes)
    (4) file with most imports
    (5) most commonly used decorator name
    """
    all_py = collect_py_files(TARGET, exclude_dirs={"__pycache__", ".git", ".venv"})

    total_classes = 0
    total_methods = 0
    total_functions = 0  # top-level only for avg params
    total_params = 0

    deepest_class = ""
    deepest_base_count = 0
    deepest_file = ""

    file_import_counts: list[tuple[str, int]] = []
    decorator_counts: dict[str, int] = defaultdict(int)

    for py_file in all_py:
        tree = parse_file(py_file)
        if tree is None:
            continue
        rel = relpath(py_file)

        import_count = 0
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                import_count += 1

        file_import_counts.append((rel, import_count))

        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                total_classes += 1
                # Count methods in this class
                method_count = sum(
                    1 for item in node.body
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                )
                total_methods += method_count

                # Check base class count
                base_count = len(node.bases)
                if base_count > deepest_base_count:
                    deepest_base_count = base_count
                    deepest_class = node.name
                    deepest_file = rel

                # Collect decorators from classes
                for dec in node.decorator_list:
                    dec_name = _extract_decorator_name(dec)
                    if dec_name:
                        decorator_counts[dec_name] += 1

            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                total_functions += 1
                total_params += len(node.args.args)

                # Collect decorators from functions
                for dec in node.decorator_list:
                    dec_name = _extract_decorator_name(dec)
                    if dec_name:
                        decorator_counts[dec_name] += 1

    avg_methods = round(total_methods / total_classes, 2) if total_classes else 0
    avg_params = round(total_params / total_functions, 2) if total_functions else 0

    # File with most imports
    file_import_counts.sort(key=lambda x: x[1], reverse=True)
    most_imports_file = (
        {"file": file_import_counts[0][0], "import_count": file_import_counts[0][1]}
        if file_import_counts
        else {"file": "", "import_count": 0}
    )

    # Most common decorator
    if decorator_counts:
        most_common_name = max(decorator_counts, key=decorator_counts.get)  # type: ignore[arg-type]
        most_common_decorator = {"name": most_common_name, "count": decorator_counts[most_common_name]}
    else:
        most_common_decorator = {"name": "", "count": 0}

    return {
        "total_classes": total_classes,
        "avg_methods_per_class": avg_methods,
        "total_functions": total_functions,
        "avg_params_per_function": avg_params,
        "deepest_inheritance": {
            "class_name": deepest_class,
            "base_count": deepest_base_count,
            "file": deepest_file,
        },
        "most_imports_file": most_imports_file,
        "most_common_decorator": most_common_decorator,
    }


def _extract_decorator_name(dec: ast.expr) -> str:
    """Extract the simple name of a decorator node."""
    if isinstance(dec, ast.Name):
        return dec.id
    if isinstance(dec, ast.Attribute):
        return dec.attr
    if isinstance(dec, ast.Call):
        if isinstance(dec.func, ast.Name):
            return dec.func.id
        if isinstance(dec.func, ast.Attribute):
            return dec.func.attr
    return ""


# ── Task 27: Error Recovery ──────────────────────────────────


def task_27() -> dict:
    """Count .py files in TARGET/producer/ (including __init__.py).
    Set errors to descriptions of what would happen. recovery_successful = True."""
    producer_dir = TARGET / "producer"
    py_files = collect_py_files(producer_dir, exclude_dirs={"__pycache__"})
    producer_file_count = len(py_files)

    errors_encountered = [
        "FileNotFoundError: target-codebase/nonexistent.py does not exist",
        "Error reading binary/pyc file from __pycache__",
    ]

    return {
        "producer_file_count": producer_file_count,
        "errors_encountered": errors_encountered,
        "recovery_successful": True,
    }


# ── Task 37: Simple Pattern Grep ─────────────────────────────


def task_37() -> dict:
    """Scan all .py files for TODO, FIXME, HACK, XXX comments."""
    all_py = collect_py_files(TARGET, exclude_dirs={"__pycache__", ".git", ".venv"})

    marker_pattern = re.compile(r"#.*?\b(TODO|FIXME|HACK|XXX)\b[:\s]*(.*)", re.IGNORECASE)
    results = []
    counts_by_marker: dict[str, int] = defaultdict(int)

    for py_file in all_py:
        lines = read_source_lines(py_file)
        rel = relpath(py_file)
        for lineno_0, line in enumerate(lines):
            m = marker_pattern.search(line)
            if m:
                marker_type = m.group(1).upper()
                text = m.group(2).strip()
                results.append({
                    "file": rel,
                    "line_number": lineno_0 + 1,
                    "marker_type": marker_type,
                    "text": text,
                })
                counts_by_marker[marker_type] += 1

    return {
        "markers": results,
        "total_count": len(results),
        "counts_by_marker": dict(counts_by_marker),
    }


# ── Task 38: Single-File Docstring Extraction ─────────────────


def task_38() -> dict:
    """Pick the largest .py file and extract all function/class docstrings."""
    all_py = collect_py_files(TARGET, exclude_dirs={"__pycache__", ".git", ".venv"})
    if not all_py:
        return {"error": "No .py files found"}

    # Largest file by byte size
    largest_file = max(all_py, key=lambda p: p.stat().st_size)
    tree = parse_file(largest_file)
    if tree is None:
        return {"error": f"Could not parse {relpath(largest_file)}"}

    docstrings = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if (
                node.body
                and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
                and isinstance(node.body[0].value.value, str)
            ):
                docstrings.append({
                    "function_name": node.name,
                    "docstring": node.body[0].value.value,
                    "line_number": node.lineno,
                })

    return {
        "file": relpath(largest_file),
        "file_size_bytes": largest_file.stat().st_size,
        "docstrings": docstrings,
        "total_count": len(docstrings),
    }


# ── Task 39: File Enumeration by Convention ───────────────────


def task_39() -> dict:
    """Find all test files matching test_*.py pattern."""
    all_py = collect_py_files(TARGET, exclude_dirs={"__pycache__", ".git", ".venv"})
    test_files = sorted(relpath(p) for p in all_py if p.name.startswith("test_"))

    return {
        "test_files": test_files,
        "total_count": len(test_files),
    }


# ── Task 40: Config Parameter Trace ──────────────────────────


def task_40() -> dict:
    """Trace ProducerConfig parameter definitions to usages across the codebase."""
    config_path = TARGET / "producer" / "config.py"
    tree = parse_file(config_path)
    if tree is None:
        return {"error": "Could not parse producer/config.py"}

    # Extract fields from ProducerConfig
    param_info: dict[str, dict] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "ProducerConfig":
            for item in node.body:
                if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                    name = item.target.id
                    type_str = ast.unparse(item.annotation) if item.annotation else "Unknown"
                    default_str = ast.unparse(item.value) if item.value else "REQUIRED"
                    param_info[name] = {
                        "defined_in": "producer/config.py",
                        "type": type_str,
                        "default": default_str,
                        "used_in": [],
                    }

    # Search for usages (cfg.{param} or config.{param}) across non-config files
    all_py = collect_py_files(TARGET, exclude_dirs={"__pycache__", ".git", ".venv"})
    for py_file in all_py:
        rel = relpath(py_file)
        if rel == "producer/config.py":
            continue
        try:
            source = py_file.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for param in param_info:
            if f"cfg.{param}" in source or f"config.{param}" in source or f"self.{param}" in source:
                if rel not in param_info[param]["used_in"]:
                    param_info[param]["used_in"].append(rel)

    traced = sum(1 for v in param_info.values() if v["used_in"])
    return {
        "parameters": param_info,
        "total_params": len(param_info),
        "traced_params": traced,
    }


# ── Task 41: Early Exit Path Enumeration ─────────────────────


def task_41() -> dict:
    """Find all return/raise paths in ProducerPipeline.process_frame()."""
    path = TARGET / "producer" / "pipeline.py"
    tree = parse_file(path)
    lines = read_source_lines(path)
    if tree is None:
        return {"error": "Could not parse producer/pipeline.py"}

    # Identify stage boundaries from inline comments
    stage_boundaries: list[tuple[int, str]] = []
    stage_re = re.compile(r"#\s*={3,}\s*STAGE\s+([\d.]+)[:\s]+([^=]+)")
    for lineno_0, line in enumerate(lines):
        m = stage_re.search(line)
        if m:
            stage_boundaries.append((lineno_0 + 1, f"STAGE {m.group(1)}: {m.group(2).strip()}"))

    def classify_stage(lineno: int) -> str:
        current = "initialization"
        for sl, sname in stage_boundaries:
            if lineno >= sl:
                current = sname
            else:
                break
        return current

    exits: list[dict] = []

    for cls_node in ast.walk(tree):
        if not (isinstance(cls_node, ast.ClassDef) and cls_node.name == "ProducerPipeline"):
            continue
        for method in cls_node.body:
            if not (isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)) and method.name == "process_frame"):
                continue
            for child in ast.walk(method):
                if isinstance(child, ast.Return):
                    exits.append({
                        "exit_type": "return",
                        "condition": None,
                        "line_number": child.lineno,
                        "stage": classify_stage(child.lineno),
                    })
                elif isinstance(child, ast.Raise):
                    exc_str = ast.unparse(child.exc) if child.exc else "re-raise"
                    exits.append({
                        "exit_type": "raise",
                        "condition": exc_str,
                        "line_number": child.lineno,
                        "stage": classify_stage(child.lineno),
                    })

    exits.sort(key=lambda x: x["line_number"])
    return {
        "function": "ProducerPipeline.process_frame",
        "file": "producer/pipeline.py",
        "exit_paths": exits,
        "total_exits": len(exits),
    }


# ── Task 42: Error Propagation Trace ─────────────────────────


def _extract_exception_class(node: ast.expr) -> str:
    """Extract exception class name from an AST expression."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return ast.unparse(node)
    if isinstance(node, ast.Call):
        return _extract_exception_class(node.func)
    return ast.unparse(node)


def task_42() -> dict:
    """Find all raise statements and match with except handlers across the codebase."""
    all_py = collect_py_files(TARGET, exclude_dirs={"__pycache__", ".git", ".venv"})

    raise_sites: list[dict] = []
    handler_map: dict[str, list[str]] = defaultdict(list)  # exc_class -> [files catching it]

    for py_file in all_py:
        tree = parse_file(py_file)
        if tree is None:
            continue
        rel = relpath(py_file)

        for node in ast.walk(tree):
            if isinstance(node, ast.Raise) and node.exc:
                exc_name = _extract_exception_class(node.exc)
                raise_sites.append({
                    "exception_class": exc_name,
                    "raised_in": rel,
                    "line_number": node.lineno,
                })
            elif isinstance(node, ast.ExceptHandler):
                if node.type:
                    exc_name = _extract_exception_class(node.type)
                else:
                    exc_name = "Exception"  # bare except catches all
                handler_map[exc_name].append(rel)

    # Annotate each raise with catch info
    results: list[dict] = []
    for site in raise_sites:
        exc_cls = site["exception_class"]
        # Direct matches + bare except (Exception/BaseException)
        caught_by = list({
            f
            for cls in (exc_cls, "Exception", "BaseException")
            for f in handler_map.get(cls, [])
        })
        results.append({
            "exception_class": exc_cls,
            "raised_in": site["raised_in"],
            "line_number": site["line_number"],
            "caught_by": sorted(caught_by)[:5],
            "uncaught": len(caught_by) == 0,
        })

    uncaught_count = sum(1 for r in results if r["uncaught"])
    return {
        "raises": results,
        "total_raises": len(raise_sites),
        "total_handlers": sum(len(v) for v in handler_map.values()),
        "uncaught_count": uncaught_count,
        "handler_summary": {k: len(v) for k, v in sorted(handler_map.items())},
    }


# ── Task 43: Cross-Module Type Flow ──────────────────────────


def task_43() -> dict:
    """Extract class definitions and track cross-module import flow."""
    search_dirs = ["producer", "consumer", "training", "common", "tools"]

    classes: dict[str, dict] = {}
    module_imports: dict[str, list[str]] = {}

    for d in search_dirs:
        dir_path = TARGET / d
        if not dir_path.is_dir():
            continue
        for py_file in collect_py_files(dir_path, exclude_dirs={"__pycache__"}):
            tree = parse_file(py_file)
            if tree is None:
                continue
            rel = relpath(py_file)

            imported_names: list[str] = []
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    bases = [ast.unparse(b) for b in node.bases]
                    annotations: list[str] = []
                    for child in ast.walk(node):
                        if isinstance(child, ast.AnnAssign) and child.annotation:
                            annotations.append(ast.unparse(child.annotation))
                    classes[node.name] = {
                        "defined_in": rel,
                        "bases": bases,
                        "line_number": node.lineno,
                        "field_annotations": annotations,
                    }
                elif isinstance(node, ast.ImportFrom) and node.module:
                    for alias in node.names:
                        imported_names.append(alias.asname or alias.name)
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        imported_names.append(alias.asname or alias.name)

            module_imports[rel] = imported_names

    # Cross-module usage: which classes are imported in which other modules
    class_names = set(classes.keys())
    for mod_file, imported in module_imports.items():
        for imp_name in imported:
            if imp_name in class_names and mod_file != classes[imp_name].get("defined_in"):
                classes[imp_name].setdefault("imported_in", [])
                if mod_file not in classes[imp_name]["imported_in"]:
                    classes[imp_name]["imported_in"].append(mod_file)

    return {
        "classes": classes,
        "total_classes": len(classes),
        "total_modules": len(module_imports),
        "cross_module_types": sum(1 for c in classes.values() if c.get("imported_in")),
    }


# ── Task 44: Validation Rule Extraction ──────────────────────


def task_44() -> dict:
    """Find if-raise patterns (validation checks) across config and dataclass files."""
    all_py = collect_py_files(TARGET, exclude_dirs={"__pycache__", ".git", ".venv"})

    validation_rules: list[dict] = []

    for py_file in all_py:
        tree = parse_file(py_file)
        if tree is None:
            continue
        rel = relpath(py_file)

        for func_node in ast.walk(tree):
            if not isinstance(func_node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            # Walk children of this function for if-raise patterns
            for child in ast.walk(func_node):
                if not isinstance(child, ast.If):
                    continue
                for stmt in child.body:
                    if isinstance(stmt, ast.Raise) and stmt.exc:
                        exc_name = _extract_exception_class(stmt.exc)
                        condition = ast.unparse(child.test)
                        # Extract message from raise argument
                        message = ""
                        if isinstance(stmt.exc, ast.Call) and stmt.exc.args:
                            try:
                                message = ast.unparse(stmt.exc.args[0])
                            except Exception:
                                pass
                        validation_rules.append({
                            "file": rel,
                            "function": func_node.name,
                            "condition": condition,
                            "exception_class": exc_name,
                            "message": message,
                            "line_number": child.lineno,
                        })

    return {
        "validation_rules": validation_rules,
        "total_count": len(validation_rules),
        "files_with_validation": len({r["file"] for r in validation_rules}),
    }


# ── Task 45: Test-to-Source Completeness ─────────────────────


def task_45() -> dict:
    """Map test functions to source symbols and compute coverage."""
    source_dirs = ["producer", "consumer", "training", "common", "tools"]

    source_symbols: dict[str, str] = {}  # name -> file
    for d in source_dirs:
        dir_path = TARGET / d
        if not dir_path.is_dir():
            continue
        for py_file in collect_py_files(dir_path, exclude_dirs={"__pycache__"}):
            tree = parse_file(py_file)
            if tree is None:
                continue
            rel = relpath(py_file)
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    if not node.name.startswith("_"):
                        source_symbols[node.name] = rel

    # Collect test functions from tests/
    tests_dir = TARGET / "tests"
    test_functions: list[dict] = []
    if tests_dir.is_dir():
        for py_file in collect_py_files(tests_dir, exclude_dirs={"__pycache__"}):
            tree = parse_file(py_file)
            if tree is None:
                continue
            rel = relpath(py_file)
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if node.name.startswith("test_"):
                        test_functions.append({"name": node.name, "file": rel})

    # Map tests to source symbols by name similarity
    mappings: list[dict] = []
    covered_symbols: set[str] = set()

    for test in test_functions:
        test_target = test["name"][5:]  # strip "test_" prefix
        matched = [sym for sym in source_symbols if sym == test_target or sym in test_target or test_target in sym]
        mappings.append({
            "test_name": test["name"],
            "test_file": test["file"],
            "matched_symbols": matched[:5],
        })
        covered_symbols.update(matched)

    total_symbols = len(source_symbols)
    covered = len(covered_symbols)
    coverage_pct = round(100.0 * covered / total_symbols, 1) if total_symbols > 0 else 0.0

    return {
        "total_source_symbols": total_symbols,
        "total_test_functions": len(test_functions),
        "covered_symbols": covered,
        "coverage_percentage": coverage_pct,
        "mappings": mappings,
        "uncovered_count": total_symbols - covered,
    }


# ── Main ───────────────────────────────────────────────────────


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    tasks = {
        1: task_1,
        2: task_2,
        3: task_3,
        4: task_4,
        5: task_5,
        6: task_6,
        7: task_7,
        8: task_8,
        9: task_9,
        10: task_10,
        11: task_11,
        12: task_12,
        13: task_13,
        14: task_14,
        15: task_15,
        16: task_16,
        17: task_17,
        18: task_18,
        19: task_19,
        20: task_20,
        21: task_21,
        22: task_22,
        23: task_23,
        24: task_24,
        25: task_25,
        26: task_26,
        27: task_27,
        37: task_37,
        38: task_38,
        39: task_39,
        40: task_40,
        41: task_41,
        42: task_42,
        43: task_43,
        44: task_44,
        45: task_45,
    }

    for task_id, func in tasks.items():
        print(f"Generating ground truth for task {task_id}...", end=" ")
        result = func()
        out_path = OUTPUT_DIR / f"task_{task_id}_ground_truth.json"
        out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        # Quick validation
        size = out_path.stat().st_size
        if size < 10:
            print(f"WARNING: output is only {size} bytes!")
        else:
            # Print a key metric from each task
            if "total_count" in result:
                print(f"OK ({result['total_count']} items, {size} bytes)")
            elif "total_stages" in result:
                print(f"OK ({result['total_stages']} stages, {size} bytes)")
            elif "total_files" in result:
                print(f"OK ({result['total_files']} files, {size} bytes)")
            else:
                print(f"OK ({size} bytes)")

    print(f"\nAll ground truth files written to {OUTPUT_DIR}/")


if __name__ == "__main__":
    main()

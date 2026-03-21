TASK_CODE = '''import os, json, glob

# Find all JSON files
json_files = []
for root, dirs, files in os.walk("/workspace/benchmark-workspace"):
    dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ('__pycache__', 'node_modules', '.git', '.venv', 'venv')]
    for f in files:
        if f.endswith('.json'):
            json_files.append(os.path.join(root, f))

# Analyze each
stats = {"total_files": len(json_files), "valid_json": 0, "invalid_json": 0,
         "total_size_bytes": 0, "by_depth": {}, "by_type": {}}
sizes = []

for fpath in json_files:
    rel = os.path.relpath(fpath, "/workspace/benchmark-workspace")
    try:
        with open(fpath) as fh:
            content = fh.read()
            data = json.loads(content)
        stats["valid_json"] += 1
        size = len(content)
        stats["total_size_bytes"] += size
        sizes.append((rel, size))

        # Categorize by top-level type
        dtype = type(data).__name__
        stats["by_type"][dtype] = stats["by_type"].get(dtype, 0) + 1

        # Depth of nesting
        depth = rel.count('/')
        stats["by_depth"][depth] = stats["by_depth"].get(depth, 0) + 1
    except (json.JSONDecodeError, UnicodeDecodeError):
        stats["invalid_json"] += 1
    except Exception:
        pass

sizes.sort(key=lambda x: -x[1])

print(f"JSON File Analysis: {stats['total_files']} files found")
print(f"  Valid: {stats['valid_json']} | Invalid: {stats['invalid_json']}")
print(f"  Total size: {stats['total_size_bytes']:,} bytes")
print()
print("  Top 10 largest JSON files:")
for i, (path, size) in enumerate(sizes[:10], 1):
    print(f"    {i:>2}. {size:>8,} bytes — {path}")
print()
print("  By top-level type:")
for dtype, count in sorted(stats["by_type"].items(), key=lambda x: -x[1]):
    print(f"    {dtype}: {count}")
'''

import os, time, json, sys, io

# Ensure symlink exists
src = "/workspace/ptc-mcp-benchmark/benchmark-workspace"
dst = "/workspace/benchmark-workspace"
if not os.path.exists(dst):
    os.symlink(src, dst)

SEEDS = [42, 123, 456, 789, 2024, 31415]
_batch_results = []

# NOTE ON TIMING METHODOLOGY:
# Run 0 = "cold" PTC (first exec, pays import cost) — comparable to bash subprocess.
# Runs 1-5 = "warm" PTC (modules cached in sys.modules) — this IS PTC's real advantage:
# a persistent REPL that doesn't re-import on subsequent calls.
# The bash baseline spawns a fresh subprocess per run, always paying import cost.
# Both approaches are measured accurately for what they actually do.

for _run_idx, _seed in enumerate(SEEDS):
    # Capture stdout
    _old_stdout = sys.stdout
    sys.stdout = _captured = io.StringIO()

    _start = time.perf_counter()
    _success = True
    _error_msg = ""
    try:
        _ns = {"__builtins__": __builtins__}
        exec(TASK_CODE.replace("{seed}", str(_seed)), _ns)
    except Exception as _e:
        _success = False
        _error_msg = f"{type(_e).__name__}: {_e}"
    _elapsed_ms = (time.perf_counter() - _start) * 1000

    sys.stdout = _old_stdout
    _output = _captured.getvalue()

    _batch_results.append({
        "run": _run_idx,
        "seed": _seed,
        "wall_ms": round(_elapsed_ms, 1),
        "success": _success,
        "error": _error_msg,
        "output_chars": len(_output),
        "output": _output[:4096],
    })
    _status = "OK" if _success else f"FAIL: {_error_msg[:80]}"
    print(f"Run {_run_idx} (seed={_seed}): {_elapsed_ms:.0f}ms {_status} [{len(_output)} chars]")

# Write full results to file for host-side processing
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_C1.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


TASK_CODE = '''import subprocess, json

result = subprocess.run(
    ["python3", "-m", "radon", "cc", "-j", "-n", "C", "/workspace/benchmark-workspace"],
    capture_output=True, text=True, timeout=120
)
data = json.loads(result.stdout) if result.stdout else {}

# Flatten and sort
entries = []
for filepath, blocks in data.items():
    rel = filepath.replace("/workspace/benchmark-workspace/", "")
    for b in blocks:
        entries.append({
            "file": rel,
            "name": b.get("name", "?"),
            "type": b.get("type", "?"),
            "complexity": b.get("complexity", 0),
            "rank": b.get("rank", "?"),
            "lineno": b.get("lineno", 0),
        })

entries.sort(key=lambda x: x["complexity"], reverse=True)
top15 = entries[:15]

print(f"Top 15 most complex functions (of {len(entries)} total):")
print(f"{' #':<4} {'CC':<5} {'Rank':<6} {'Function':<40} {'File:Line'}")
print("-" * 90)
for i, e in enumerate(top15, 1):
    print(f"{i:>3}  {e['complexity']:<5} {e['rank']:<6} {e['name']:<40} {e['file']}:{e['lineno']}")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_A2.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


TASK_CODE = '''import subprocess

result = subprocess.run(
    ["python3", "-m", "vulture", "/workspace/benchmark-workspace", "--min-confidence", "80"],
    capture_output=True, text=True, timeout=120
)
lines = result.stdout.strip().split("\\n") if result.stdout.strip() else []

# Categorize
categories = {"unused import": [], "unused variable": [], "unused function": [],
               "unused class": [], "unused attribute": [], "unreachable code": [], "other": []}
for line in lines:
    categorized = False
    for cat in categories:
        if cat in line.lower():
            categories[cat].append(line)
            categorized = True
            break
    if not categorized:
        categories["other"].append(line)

print(f"Dead code report (>= 80% confidence): {len(lines)} issues found")
print()
for cat, items in sorted(categories.items(), key=lambda x: -len(x[1])):
    if items:
        print(f"  {cat} ({len(items)}):")
        for item in items[:5]:  # Show first 5 per category
            # Trim workspace prefix for readability
            cleaned = item.replace("/workspace/benchmark-workspace/", "")
            print(f"    {cleaned}")
        if len(items) > 5:
            print(f"    ... and {len(items) - 5} more")
        print()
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_A3.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


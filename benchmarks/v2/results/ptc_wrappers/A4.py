TASK_CODE = '''import subprocess, json

result = subprocess.run(
    ["python3", "-m", "bandit", "-r", "-f", "json", "-q", "/workspace/benchmark-workspace"],
    capture_output=True, text=True, timeout=180
)
raw_size = len(result.stdout)

data = json.loads(result.stdout) if result.stdout else {"results": [], "metrics": {}}
results_list = data.get("results", [])
metrics = data.get("metrics", {})

# Categorize by severity
by_severity = {"HIGH": [], "MEDIUM": [], "LOW": []}
for issue in results_list:
    sev = issue.get("issue_severity", "LOW")
    by_severity.setdefault(sev, []).append({
        "test_id": issue.get("test_id", ""),
        "test_name": issue.get("test_name", ""),
        "issue_text": issue.get("issue_text", ""),
        "filename": issue.get("filename", "").replace("/workspace/benchmark-workspace/", ""),
        "line": issue.get("line_number", 0),
        "confidence": issue.get("issue_confidence", ""),
    })

# Summary
total = len(results_list)
files_scanned = metrics.get("_totals", {}).get("loc", 0)
print(f"Security Audit Summary")
print(f"  Files scanned: {len(metrics) - 1} | Total issues: {total}")
print(f"  Raw bandit JSON: {raw_size:,} chars | This summary: ~estimate")
print()
for sev in ["HIGH", "MEDIUM", "LOW"]:
    issues = by_severity.get(sev, [])
    print(f"  {sev} ({len(issues)}):")
    for iss in issues[:3]:
        print(f"    [{iss['test_id']}] {iss['issue_text'][:80]}")
        print(f"           {iss['filename']}:{iss['line']}")
    if len(issues) > 3:
        print(f"    ... and {len(issues) - 3} more")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_A4.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


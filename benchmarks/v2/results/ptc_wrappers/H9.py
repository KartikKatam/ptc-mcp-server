TASK_CODE = '''import random, re
from collections import Counter

SEED = {seed}
random.seed(SEED)

# Generate 8000-line build log
log_lines = []
steps = ["checkout", "install_deps", "compile_core", "compile_plugins",
         "lint", "typecheck", "unit_tests", "integration_tests",
         "build_docker", "push_artifacts", "deploy_staging", "smoke_tests"]

for step in steps:
    # Step header
    duration = random.uniform(5, 120)
    n_lines = random.randint(50, 800)

    # Some steps fail
    h = hash(f"{step}{SEED}") % 100
    will_fail = h < 15  # 15% chance of failure
    has_warnings = h < 40  # 40% chance of warnings

    log_lines.append(f"[STEP] {step} — starting")
    for i in range(n_lines):
        if will_fail and i == n_lines - 5:
            log_lines.append(f"[ERROR] {step}: compilation failed: undefined reference to `process_batch`")
            log_lines.append(f"[ERROR] {step}: in file src/{step}/core.cpp:142")
            log_lines.append(f"[ERROR] {step}: make returned exit code 2")
        elif has_warnings and i % 100 == 0:
            log_lines.append(f"[WARN] {step}: deprecated API usage at line {random.randint(1,500)}")
        else:
            log_lines.append(f"[INFO] {step}: processing chunk {i}/{n_lines}")

    status = "FAILED" if will_fail else "OK"
    log_lines.append(f"[STEP] {step} — {status} ({duration:.1f}s)")

# Analyze internally — only print actionable findings
errors = [l for l in log_lines if "[ERROR]" in l]
warnings = [l for l in log_lines if "[WARN]" in l]
step_times = {}
for l in log_lines:
    m = re.match('[[]STEP[]] (\\w+) . (?:OK|FAILED) [(](\\d+[.]\\d+)s[)]', l)
    if m:
        step_times[m.group(1)] = float(m.group(2))

failed_steps = [l for l in log_lines if "FAILED" in l and "[STEP]" in l]

print(f"Build log analysis: {len(log_lines)} lines")
print(f"  Errors: {len(errors)}, Warnings: {len(warnings)}")
print(f"  Failed steps: {len(failed_steps)}")
print()

# Only show failures and slow steps
if failed_steps:
    print("Failed steps:")
    for l in failed_steps:
        print(f"  {l}")
    print()
    # Show unique error messages
    error_msgs = set()
    for e in errors:
        msg = e.split(": ", 2)[-1] if ": " in e else e
        error_msgs.add(msg)
    print(f"Unique errors ({len(error_msgs)}):")
    for msg in sorted(error_msgs):
        print(f"  {msg}")
    print()

# Timing: flag steps > 60s
slow = [(s, t) for s, t in step_times.items() if t > 60]
if slow:
    print(f"Slow steps (>60s):")
    for s, t in sorted(slow, key=lambda x: -x[1]):
        print(f"  {s}: {t:.1f}s")

total_time = sum(step_times.values())
print(f"\\nTotal build time: {total_time:.0f}s")
hotspots = Counter(l.split(":")[0].split("] ")[1] for l in warnings).most_common(3)
print(f"Warning hotspots: {hotspots}")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_H9.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


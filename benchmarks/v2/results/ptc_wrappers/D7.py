TASK_CODE = '''import numpy as np

SEED = {seed}
rng = np.random.default_rng(SEED)

# Pipeline stages: (name, WCET_ms, period_ms)
stages = [
    ("frame_capture", 2, 33),      # 30 FPS
    ("detection", 15, 33),          # Must complete within frame
    ("tracking", 5, 33),
    ("ocr", 20, 100),              # 10 Hz
    ("plate_lookup", 10, 100),
    ("alert_dispatch", 3, 200),    # 5 Hz
    ("logging", 5, 500),           # 2 Hz
]

# Sort by period (Rate Monotonic priority assignment)
stages.sort(key=lambda x: x[1])  # Already sorted by period
n = len(stages)

print("Real-Time Scheduling Analysis")
print(f"  {n} pipeline stages, Rate Monotonic Assignment")
print()

# 1. Utilization test
utilizations = [(name, wcet/period) for name, wcet, period in stages]
total_util = sum(u for _, u in utilizations)
liu_layland_bound = n * (2**(1/n) - 1)

print("  Utilization:")
for name, u in utilizations:
    print(f"    {name:<20} U={u:.4f}")
print(f"    {'TOTAL':<20} U={total_util:.4f}")
print(f"    Liu-Layland bound: {liu_layland_bound:.4f}")
print(f"    RMA sufficient condition: {'PASS' if total_util <= liu_layland_bound else 'INCONCLUSIVE'}")
print()

# 2. Exact Response Time Analysis (RTA)
print("  Exact Response Time Analysis:")
schedulable = True
for i, (name_i, wcet_i, period_i) in enumerate(stages):
    # R_i = C_i + sum_j<i(ceil(R_i / T_j) * C_j)
    r = wcet_i
    for iteration in range(100):
        r_new = wcet_i
        for j in range(i):
            name_j, wcet_j, period_j = stages[j]
            r_new += int(np.ceil(r / period_j)) * wcet_j
        if r_new == r:
            break
        if r_new > period_i:
            r = r_new
            break
        r = r_new

    meets_deadline = r <= period_i
    if not meets_deadline:
        schedulable = False
    status = "OK" if meets_deadline else "MISS"
    slack = period_i - r
    print(f"    {name_i:<20} R={r:>5}ms  T={period_i:>5}ms  slack={slack:>5}ms  [{status}]")

print(f"    Overall: {'SCHEDULABLE' if schedulable else 'NOT SCHEDULABLE'}")
print()

# 3. Monte Carlo jitter simulation
N_SIM = 10000
print(f"  Jitter Impact Simulation (N={N_SIM}):")
jitter_std_ms = 2.0

deadline_misses = {name: 0 for name, _, _ in stages}
response_times = {name: [] for name, _, _ in stages}

for sim in range(N_SIM):
    for i, (name_i, wcet_i, period_i) in enumerate(stages):
        # Add jitter to WCET
        actual_wcet = max(1, wcet_i + rng.normal(0, jitter_std_ms))

        # Simplified RTA with jittered WCETs
        r = actual_wcet
        for j in range(i):
            name_j, wcet_j, _ = stages[j]
            jittered_j = max(1, wcet_j + rng.normal(0, jitter_std_ms))
            period_j = stages[j][2]
            r += int(np.ceil(r / period_j)) * jittered_j

        response_times[name_i].append(r)
        if r > period_i:
            deadline_misses[name_i] += 1

print(f"  Jitter std: {jitter_std_ms}ms")
for name, _, period in stages:
    rts = np.array(response_times[name])
    miss_rate = deadline_misses[name] / N_SIM * 100
    print(f"    {name:<20} P50={np.percentile(rts, 50):>6.1f}ms  P99={np.percentile(rts, 99):>6.1f}ms  miss={miss_rate:>5.1f}%")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_D7.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


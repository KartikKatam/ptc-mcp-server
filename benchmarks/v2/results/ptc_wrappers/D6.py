TASK_CODE = '''import numpy as np

SEED = {seed}
rng = np.random.default_rng(SEED)

# Pipeline config
SIM_DURATION = 300.0  # seconds
QUEUE_CAPACITY = 100
PRODUCER_RATE = 30.0  # items/sec (e.g., 30 FPS camera)
CONSUMER_MEAN_TIME = 0.04  # 40ms mean processing (25 FPS throughput)
CONSUMER_STD_TIME = 0.01   # Processing time variation

# Simulate discrete events
dt = 0.001  # 1ms time steps
n_steps = int(SIM_DURATION / dt)

queue = []
completed = []
dropped = 0
queue_depths = []
sample_interval = int(0.1 / dt)  # Sample every 100ms

next_produce = 0.0
consumer_busy_until = 0.0

for step in range(n_steps):
    t = step * dt

    # Producer: generate items at fixed rate with jitter
    if t >= next_produce:
        if len(queue) < QUEUE_CAPACITY:
            queue.append({"arrive": t})
        else:
            dropped += 1
        inter_arrival = rng.exponential(1.0 / PRODUCER_RATE)
        next_produce = t + inter_arrival

    # Consumer: process if available and not busy
    if t >= consumer_busy_until and queue:
        item = queue.pop(0)
        process_time = max(0.005, rng.normal(CONSUMER_MEAN_TIME, CONSUMER_STD_TIME))
        consumer_busy_until = t + process_time
        completed.append({
            "arrive": item["arrive"],
            "start": t,
            "end": t + process_time,
            "latency": (t + process_time) - item["arrive"],
            "queue_wait": t - item["arrive"],
        })

    # Sample queue depth periodically
    if step % sample_interval == 0:
        queue_depths.append(len(queue))

total_produced = len(completed) + dropped + len(queue)
latencies = np.array([c["latency"] for c in completed])
queue_waits = np.array([c["queue_wait"] for c in completed])
queue_depths = np.array(queue_depths)

print(f"Pipeline Throughput Simulation ({SIM_DURATION:.0f}s)")
print(f"  Producer: {PRODUCER_RATE:.0f} items/s | Consumer: ~{1/CONSUMER_MEAN_TIME:.0f} items/s")
print(f"  Queue capacity: {QUEUE_CAPACITY}")
print()
print(f"  Throughput:")
print(f"    Produced: {total_produced:,} | Completed: {len(completed):,} | Dropped: {dropped:,}")
print(f"    Drop rate: {dropped/total_produced*100:.2f}%")
print(f"    Effective throughput: {len(completed)/SIM_DURATION:.1f} items/s")
print()
print(f"  End-to-end Latency:")
print(f"    Mean: {latencies.mean()*1000:.1f}ms | Std: {latencies.std()*1000:.1f}ms")
print(f"    P50: {np.percentile(latencies, 50)*1000:.1f}ms")
print(f"    P95: {np.percentile(latencies, 95)*1000:.1f}ms")
print(f"    P99: {np.percentile(latencies, 99)*1000:.1f}ms")
print(f"    Max: {latencies.max()*1000:.1f}ms")
print()
print(f"  Queue Wait Time:")
print(f"    Mean: {queue_waits.mean()*1000:.1f}ms | Max: {queue_waits.max()*1000:.1f}ms")
print()
print(f"  Queue Depth:")
print(f"    Mean: {queue_depths.mean():.1f} | Max: {queue_depths.max()}")
print(f"    Std: {queue_depths.std():.1f}")
print(f"    % time at capacity: {(queue_depths >= QUEUE_CAPACITY).mean()*100:.1f}%")
print()
# Capacity planning
for rate_mult in [0.8, 1.0, 1.2, 1.5]:
    load = PRODUCER_RATE * rate_mult
    utilization = load * CONSUMER_MEAN_TIME
    status = "OK" if utilization < 0.85 else "WARNING" if utilization < 1.0 else "OVERLOADED"
    print(f"  At {load:.0f} items/s: utilization={utilization:.1%} [{status}]")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_D6.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


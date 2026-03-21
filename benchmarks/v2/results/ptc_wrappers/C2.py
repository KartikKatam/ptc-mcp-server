TASK_CODE = '''import numpy as np
from scipy import stats as sp_stats

SEED = {seed}
rng = np.random.default_rng(SEED)
EPOCHS = 80
SWEEPS = 4

# Simulate 4 training sweeps with different characteristics
sweep_configs = [
    {"lr": 0.001, "noise": 0.02, "name": "baseline"},
    {"lr": 0.01, "noise": 0.05, "name": "high_lr"},
    {"lr": 0.001, "noise": 0.02, "name": "overfit"},
    {"lr": 0.0001, "noise": 0.01, "name": "slow_converge"},
]

sweeps = {}
for cfg in sweep_configs:
    train_loss = np.zeros(EPOCHS)
    val_loss = np.zeros(EPOCHS)
    base = 2.0

    for e in range(EPOCHS):
        decay = np.exp(-cfg["lr"] * 50 * (e + 1))
        train_loss[e] = base * decay + rng.normal(0, cfg["noise"])

        # Inject anomalies based on sweep type
        if cfg["name"] == "high_lr" and 30 <= e <= 35:
            train_loss[e] += rng.uniform(0.3, 0.8)  # Loss spike

        overfit_gap = 0.0
        if cfg["name"] == "overfit" and e > 40:
            overfit_gap = 0.005 * (e - 40)  # Growing val-train gap

        val_loss[e] = train_loss[e] + abs(rng.normal(0, cfg["noise"] * 1.5)) + overfit_gap

    sweeps[cfg["name"]] = {"train": train_loss, "val": val_loss, "config": cfg}

# Anomaly detection
print("Training Sweep Analysis (4 sweeps x 80 epochs)")
print()

for name, data in sweeps.items():
    train = data["train"]
    val = data["val"]
    anomalies = []

    # Detect spikes: point > 2 std above rolling mean
    window = 5
    for i in range(window, len(train)):
        rolling_mean = np.mean(train[i-window:i])
        rolling_std = np.std(train[i-window:i])
        if rolling_std > 0 and train[i] > rolling_mean + 2 * rolling_std:
            anomalies.append(f"  spike at epoch {i} (loss={train[i]:.4f}, expected ~{rolling_mean:.4f})")

    # Detect divergence: loss increasing for 5+ consecutive epochs
    increasing_streak = 0
    for i in range(1, len(train)):
        if train[i] > train[i-1]:
            increasing_streak += 1
            if increasing_streak >= 5:
                anomalies.append(f"  divergence at epoch {i-4}-{i}")
                break
        else:
            increasing_streak = 0

    # Detect overfitting: val-train gap exceeding threshold
    gap = val - train
    if np.any(gap[40:] > 0.1):
        first_overfit = 40 + np.argmax(gap[40:] > 0.1)
        anomalies.append(f"  overfitting starts at epoch {first_overfit} (gap={gap[first_overfit]:.4f})")

    # Detect plateau: std of last 20 epochs < threshold
    last_20_std = np.std(train[-20:])
    if last_20_std < 0.005:
        anomalies.append(f"  plateau in last 20 epochs (std={last_20_std:.6f})")

    final_train = train[-1]
    final_val = val[-1]
    print(f"  {name}:")
    print(f"    Final: train={final_train:.4f}, val={final_val:.4f}, gap={final_val-final_train:.4f}")
    if anomalies:
        print(f"    Anomalies ({len(anomalies)}):")
        for a in anomalies:
            print(f"      {a}")
    else:
        print("    No anomalies detected")
    print()

# Cross-sweep comparison
print("Cross-Sweep Comparison:")
final_losses = {name: data["val"][-1] for name, data in sweeps.items()}
best = min(final_losses, key=final_losses.get)
worst = max(final_losses, key=final_losses.get)
print(f"  Best final val loss: {best} ({final_losses[best]:.4f})")
print(f"  Worst final val loss: {worst} ({final_losses[worst]:.4f})")

# Convergence speed: epochs to reach 0.5 val loss
for name, data in sweeps.items():
    below = np.where(data["val"] < 0.5)[0]
    if len(below) > 0:
        print(f"  {name}: reached val<0.5 at epoch {below[0]}")
    else:
        print(f"  {name}: never reached val<0.5")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_C2.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


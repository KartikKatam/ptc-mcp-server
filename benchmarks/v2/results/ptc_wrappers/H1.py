TURNS = [
    '''import numpy as np
import pandas as pd

SEED = {seed}
rng = np.random.default_rng(SEED)
N_EPOCHS = 200
N_STEPS_PER_EPOCH = 100

# Simulate realistic training with LR schedule and anomalies
epochs = np.repeat(np.arange(N_EPOCHS), N_STEPS_PER_EPOCH)
steps = np.arange(len(epochs))
lr_schedule = np.where(epochs < 50, 1e-3,
              np.where(epochs < 120, 5e-4,
              np.where(epochs < 170, 1e-4, 5e-5)))

# Base loss curve with noise
base_loss = 2.5 * np.exp(-steps / 5000) + 0.15 + rng.normal(0, 0.02, len(steps))

# Inject anomalies: loss spikes at LR transitions and random points
anomaly_epochs = [50, 51, 120, 121, rng.integers(60, 100), rng.integers(130, 160)]
for ae in anomaly_epochs:
    mask = epochs == ae
    base_loss[mask] += rng.uniform(0.3, 0.8)

df = pd.DataFrame({
    "epoch": epochs, "step": steps,
    "loss": np.clip(base_loss, 0, 5).round(4),
    "lr": lr_schedule,
    "accuracy": np.clip(1 - base_loss * 0.3 + rng.normal(0, 0.01, len(steps)), 0, 1).round(4),
    "gpu_mem_mb": (4096 + rng.normal(0, 50, len(steps))).round(0),
})

print(f"Training log: {len(df):,} entries, {N_EPOCHS} epochs")
print(f"  Loss: {df['loss'].iloc[0]:.3f} → {df['loss'].iloc[-1]:.3f}")
print(f"  Best loss: {df['loss'].min():.4f} at step {df['loss'].idxmin()}")
print(f"  LR schedule: {sorted(set(lr_schedule))}")
print(f"  Data in namespace: df ({df.memory_usage(deep=True).sum()//1024} KB)")
''',
    '''# df persists from Turn 1
epoch_stats = df.groupby("epoch").agg(
    mean_loss=("loss", "mean"),
    std_loss=("loss", "std"),
    max_loss=("loss", "max"),
    lr=("lr", "first"),
).reset_index()

# Detect anomalies: epochs where mean loss is >2 std above rolling median
rolling = epoch_stats["mean_loss"].rolling(10, center=True, min_periods=3).median()
threshold = rolling + 2 * epoch_stats["mean_loss"].rolling(10, min_periods=3).std()
epoch_stats["is_anomaly"] = epoch_stats["mean_loss"] > threshold
anomalies = epoch_stats[epoch_stats["is_anomaly"]].sort_values("mean_loss", ascending=False)

print(f"Anomaly detection: {len(anomalies)} anomalous epochs out of {len(epoch_stats)}")
for _, row in anomalies.head(5).iterrows():
    print(f"  Epoch {int(row['epoch']):>3}: loss={row['mean_loss']:.4f} (max={row['max_loss']:.4f}) lr={row['lr']:.0e}")
''',
    '''# epoch_stats and anomalies persist from Turn 2
lr_changes = epoch_stats[epoch_stats["lr"].diff().abs() > 0]
print(f"LR schedule changes at epochs: {list(lr_changes['epoch'].values)}")
print()

# Check if anomalies cluster near LR changes
for _, change in lr_changes.iterrows():
    nearby = anomalies[abs(anomalies["epoch"] - change["epoch"]) <= 2]
    if len(nearby) > 0:
        print(f"  LR change at epoch {int(change['epoch'])} ({change['lr']:.0e}): {len(nearby)} anomalies within ±2 epochs")

# Recommendation
print()
if len(anomalies) > 0:
    worst = anomalies.iloc[0]
    print(f"Recommendation: Investigate epoch {int(worst['epoch'])} (loss={worst['mean_loss']:.4f})")
    if any(abs(worst["epoch"] - lr_changes["epoch"]) <= 2):
        print(f"  Likely cause: LR schedule transition — consider warmup/cooldown")
    else:
        print(f"  Not correlated with LR change — check data pipeline or gradient explosion")
''',
]

import os, time, json, sys, io

# Ensure symlink exists
src = "/workspace/ptc-mcp-benchmark/benchmark-workspace"
dst = "/workspace/benchmark-workspace"
if not os.path.exists(dst):
    os.symlink(src, dst)

SEEDS = [42, 123, 456, 789, 2024, 31415]
_batch_results = []

for _run_idx, _seed in enumerate(SEEDS):
    _ns = {"__builtins__": __builtins__}
    _old_stdout = sys.stdout
    sys.stdout = _captured = io.StringIO()

    _total_ms = 0
    _success = True
    _error_msg = ""

    for _turn_idx, _turn_code in enumerate(TURNS):
        _code = _turn_code.replace("{seed}", str(_seed))
        _start = time.perf_counter()
        try:
            exec(_code, _ns)
        except Exception as _e:
            _success = False
            _error_msg = f"Turn {_turn_idx}: {type(_e).__name__}: {_e}"
            _total_ms += (time.perf_counter() - _start) * 1000
            break
        _total_ms += (time.perf_counter() - _start) * 1000

    sys.stdout = _old_stdout
    _output = _captured.getvalue()

    _batch_results.append({
        "run": _run_idx,
        "seed": _seed,
        "wall_ms": round(_total_ms, 1),
        "success": _success,
        "error": _error_msg,
        "output_chars": len(_output),
        "output": _output[:4096],
        "tool_calls": len(TURNS),
    })
    _status = "OK" if _success else f"FAIL: {_error_msg[:80]}"
    print(f"Run {_run_idx} (seed={_seed}): {_total_ms:.0f}ms {_status} [{len(_output)} chars]")

# Write full results to file
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_H1.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


TASK_CODE = '''import numpy as np
import pandas as pd
from scipy import stats as sp_stats

SEED = {seed}
rng = np.random.default_rng(SEED)
N = 100_000

# Generate synthetic dataset
df = pd.DataFrame({
    "user_id": rng.integers(1, 5001, N),
    "category": rng.choice(["A", "B", "C", "D", "E"], N),
    "amount": rng.lognormal(3, 1, N).round(2),
    "duration_s": rng.exponential(30, N).round(1),
    "success": rng.choice([True, False], N, p=[0.85, 0.15]),
    "timestamp": pd.date_range("2024-01-01", periods=N, freq="30s"),
})

print(f"Dataset: {len(df):,} rows x {len(df.columns)} columns")
print(f"  Memory: {df.memory_usage(deep=True).sum() / 1024 / 1024:.1f} MB")
print()

# Group-by aggregations
print("Group-by Category:")
agg = df.groupby("category").agg(
    count=("amount", "count"),
    mean_amount=("amount", "mean"),
    median_amount=("amount", "median"),
    std_amount=("amount", "std"),
    success_rate=("success", "mean"),
    mean_duration=("duration_s", "mean"),
).round(2)
print(agg.to_string())
print()

# Correlations
numeric_cols = ["amount", "duration_s"]
corr = df[numeric_cols].corr()
print("Correlations:")
print(corr.to_string())
print()

# Outlier detection (IQR method)
print("Outlier Detection (IQR):")
for col in ["amount", "duration_s"]:
    q1 = df[col].quantile(0.25)
    q3 = df[col].quantile(0.75)
    iqr = q3 - q1
    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr
    outliers = df[(df[col] < lower) | (df[col] > upper)]
    print(f"  {col}: {len(outliers):,} outliers ({len(outliers)/len(df)*100:.1f}%)")
    print(f"    Range: [{lower:.2f}, {upper:.2f}], outlier range: [{df[col].min():.2f}, {df[col].max():.2f}]")

# Top users by total amount
print()
print("Top 10 users by total amount:")
top_users = df.groupby("user_id")["amount"].sum().nlargest(10)
for uid, total in top_users.items():
    print(f"  User {uid}: ${total:,.2f}")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_C3.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


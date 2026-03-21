TURNS = [
    '''import numpy as np

SEED = {seed}
rng = np.random.default_rng(SEED)

# Simulate 3 model versions with 500 test samples each
N_SAMPLES = 500
test_inputs = rng.normal(0, 1, (N_SAMPLES, 10))

# Ground truth: nonlinear function
ground_truth = np.sin(test_inputs[:, 0]) + 0.5 * test_inputs[:, 1]**2

# Model predictions with version-specific characteristics
models = {
    "v1.0": ground_truth + rng.normal(0, 0.15, N_SAMPLES),       # baseline, decent
    "v1.1": ground_truth + rng.normal(0, 0.12, N_SAMPLES),       # improved overall
    "v1.2": ground_truth + rng.normal(0, 0.10, N_SAMPLES),       # best overall, but...
}
# v1.2 has a regression on extreme values
extreme_mask = np.abs(test_inputs[:, 0]) > 1.5
models["v1.2"][extreme_mask] += rng.normal(0, 0.5, extreme_mask.sum())

# Compute per-model metrics
for name, preds in models.items():
    mse = np.mean((preds - ground_truth) ** 2)
    mae = np.mean(np.abs(preds - ground_truth))
    print(f"  {name}: MSE={mse:.4f}, MAE={mae:.4f}")

print(f"\\nLoaded {len(models)} model versions, {N_SAMPLES} samples each")
print(f"  Extreme value samples (|x₀|>1.5): {extreme_mask.sum()}")
print(f"  Data in namespace: models, ground_truth, test_inputs, extreme_mask")
''',
    '''# models, ground_truth, test_inputs, extreme_mask persist from Turn 1
import numpy as np

# Find regressions: per-sample comparison v1.2 vs v1.1
v11_errors = np.abs(models["v1.1"] - ground_truth)
v12_errors = np.abs(models["v1.2"] - ground_truth)

# Regression = v1.2 worse than v1.1
regressions = v12_errors > v11_errors * 1.2  # 20% worse threshold
n_regressions = regressions.sum()

# Breakdown by input range
normal_mask = ~extreme_mask
print(f"Regression analysis (v1.2 vs v1.1):")
print(f"  Total regressions: {n_regressions}/{len(regressions)} ({n_regressions/len(regressions)*100:.1f}%)")
print(f"  Normal range: {regressions[normal_mask].sum()}/{normal_mask.sum()}")
print(f"  Extreme range: {regressions[extreme_mask].sum()}/{extreme_mask.sum()}")
print()

# Per-range metrics
for label, mask in [("normal", normal_mask), ("extreme", extreme_mask)]:
    v11_mse = np.mean(v11_errors[mask] ** 2)
    v12_mse = np.mean(v12_errors[mask] ** 2)
    delta = (v12_mse - v11_mse) / v11_mse * 100
    print(f"  {label}: v1.1 MSE={v11_mse:.4f}, v1.2 MSE={v12_mse:.4f} ({'+' if delta > 0 else ''}{delta:.1f}%)")
''',
    '''# models, ground_truth, extreme_mask, regressions persist
import numpy as np
from scipy import stats

# Statistical significance: paired t-test on errors
v11_errors = np.abs(models["v1.1"] - ground_truth)
v12_errors = np.abs(models["v1.2"] - ground_truth)

# Overall
t_stat, p_value = stats.ttest_rel(v12_errors, v11_errors)
overall_better = np.mean(v12_errors) < np.mean(v11_errors)

# Extreme range only
t_ext, p_ext = stats.ttest_rel(v12_errors[extreme_mask], v11_errors[extreme_mask])
extreme_regression = np.mean(v12_errors[extreme_mask]) > np.mean(v11_errors[extreme_mask])

print(f"Statistical analysis:")
print(f"  Overall: t={t_stat:.3f}, p={p_value:.4f}, v1.2 {'better' if overall_better else 'worse'}")
print(f"  Extreme: t={t_ext:.3f}, p={p_ext:.4f}, v1.2 {'regressed' if extreme_regression else 'OK'}")
print()

if extreme_regression and p_ext < 0.05:
    print(f"⚠ REGRESSION DETECTED: v1.2 significantly worse on extreme values")
    print(f"  Recommendation: Deploy v1.2 with input range guard (|x₀| ≤ 1.5)")
    print(f"  Alternative: Fall back to v1.1 for extreme inputs")
elif overall_better and p_value < 0.05:
    print(f"✓ v1.2 significantly better overall — safe to deploy")
else:
    print(f"  No significant difference — keep v1.1")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_H16.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


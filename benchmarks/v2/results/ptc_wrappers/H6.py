TURNS = [
    '''import numpy as np
import pandas as pd

SEED = {seed}
rng = np.random.default_rng(SEED)

# Simulate 5 experiment configurations
configs = {
    "baseline":    {"lr": 1e-3, "batch": 32, "aug": False, "dropout": 0.0},
    "high_lr":     {"lr": 5e-3, "batch": 32, "aug": False, "dropout": 0.0},
    "augmented":   {"lr": 1e-3, "batch": 32, "aug": True,  "dropout": 0.0},
    "regularized": {"lr": 1e-3, "batch": 32, "aug": True,  "dropout": 0.3},
    "large_batch": {"lr": 2e-3, "batch": 128, "aug": True, "dropout": 0.2},
}

# Each config has 10 eval runs (simulating cross-val or repeated runs)
experiments = {}
for name, cfg in configs.items():
    base_acc = 0.85 + 0.03 * cfg["aug"] + 0.02 * (cfg["dropout"] > 0) - 0.01 * (cfg["lr"] > 3e-3)
    experiments[name] = {
        "config": cfg,
        "accuracies": np.clip(rng.normal(base_acc, 0.015, 10), 0.5, 1.0).round(4).tolist(),
        "losses": np.clip(rng.normal(1 - base_acc, 0.02, 10), 0, 1).round(4).tolist(),
        "train_time_min": round(rng.uniform(10, 60) * cfg["batch"] / 32, 1),
    }

print(f"Loaded {len(experiments)} experiment configurations, 10 runs each")
for name, exp in experiments.items():
    acc = np.array(exp["accuracies"])
    print(f"  {name}: acc={acc.mean():.4f}±{acc.std():.4f}")
''',
    '''# experiments persists from Turn 1
import numpy as np

baseline_acc = np.array(experiments["baseline"]["accuracies"])
print(f"Best config comparison (vs baseline={np.mean(baseline_acc):.4f}):")
print()

best_name = max(experiments, key=lambda n: np.mean(experiments[n]["accuracies"]))
best = experiments[best_name]
best_acc = np.array(best["accuracies"])

for name, exp in sorted(experiments.items(), key=lambda x: -np.mean(x[1]["accuracies"])):
    acc = np.array(exp["accuracies"])
    delta = np.mean(acc) - np.mean(baseline_acc)
    print(f"  {name:>15}: {np.mean(acc):.4f} ({'+' if delta >= 0 else ''}{delta:.4f})")

print(f"\\nBest: {best_name} ({np.mean(best_acc):.4f})")
''',
    '''# experiments persists from Turns 1-2
import numpy as np
from scipy import stats

baseline_acc = np.array(experiments["baseline"]["accuracies"])
best_name = max(experiments, key=lambda n: np.mean(experiments[n]["accuracies"]))
best_acc = np.array(experiments[best_name]["accuracies"])

# Paired t-test
t_stat, p_value = stats.ttest_rel(best_acc, baseline_acc)
significant = p_value < 0.05
effect_size = (np.mean(best_acc) - np.mean(baseline_acc)) / np.std(baseline_acc)

print(f"Statistical test: {best_name} vs baseline")
print(f"  t={t_stat:.3f}, p={p_value:.4f}")
print(f"  Significant at α=0.05: {'YES' if significant else 'NO'}")
print(f"  Effect size (Cohen's d): {effect_size:.3f}")
print(f"  Recommendation: {'Deploy {}'.format(best_name) if significant else 'Keep baseline — no significant improvement'}")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_H6.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


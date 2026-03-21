TASK_CODE = '''import numpy as np
import optuna

SEED = {seed}
optuna.logging.set_verbosity(optuna.logging.WARNING)

# Objective: simulate OCR accuracy as function of augmentation parameters
# This is a realistic surrogate — real training would take hours
def objective(trial):
    brightness = trial.suggest_float("brightness_range", 0.5, 2.0)
    contrast = trial.suggest_float("contrast_range", 0.5, 2.0)
    rotation = trial.suggest_float("rotation_deg", 0, 30)
    blur_sigma = trial.suggest_float("blur_sigma", 0, 3.0)
    noise_std = trial.suggest_float("noise_std", 0, 0.1)

    # Surrogate function (known optimum near brightness=1.2, contrast=1.3, rotation=10, blur=0.5, noise=0.02)
    rng = np.random.default_rng(trial.number + SEED)
    score = (
        0.95
        - 0.1 * abs(brightness - 1.2)
        - 0.08 * abs(contrast - 1.3)
        - 0.005 * abs(rotation - 10)
        - 0.05 * abs(blur_sigma - 0.5)
        - 0.8 * abs(noise_std - 0.02)
        + rng.normal(0, 0.005)  # Noise
    )
    return float(np.clip(score, 0, 1))

study = optuna.create_study(
    direction="maximize",
    sampler=optuna.samplers.TPESampler(seed=SEED),
)
study.optimize(objective, n_trials=50)

# Results
best = study.best_trial
print(f"Bayesian Optimization: 50 trials")
print()
print(f"  Best trial: #{best.number}")
print(f"  Best value: {best.value:.4f}")
print(f"  Best params:")
for k, v in best.params.items():
    print(f"    {k}: {v:.4f}")
print()

# Parameter importance
importance = optuna.importance.get_param_importances(study)
print(f"  Parameter importance:")
for param, imp in sorted(importance.items(), key=lambda x: -x[1]):
    bar = "█" * int(imp * 40)
    print(f"    {param:<20} {imp:.4f} {bar}")
print()

# Convergence
print(f"  Convergence:")
best_so_far = float("-inf")
milestones = []
for trial in study.trials:
    if trial.value and trial.value > best_so_far:
        best_so_far = trial.value
        milestones.append((trial.number, best_so_far))
for num, val in milestones[-5:]:
    print(f"    Trial {num:>3}: {val:.4f}")

# Top 5 trials
print()
print(f"  Top 5 trials:")
top5 = sorted(study.trials, key=lambda t: t.value if t.value else 0, reverse=True)[:5]
for t in top5:
    params_str = ", ".join(f"{k}={v:.2f}" for k, v in t.params.items())
    print(f"    #{t.number}: {t.value:.4f} [{params_str}]")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_E2.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


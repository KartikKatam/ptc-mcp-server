TURNS = [
    '''import numpy as np
import pandas as pd

SEED = {seed}
rng = np.random.default_rng(SEED)
N = 10000

# Generate synthetic OCR results
df = pd.DataFrame({
    "plate_id": [f"P{i:05d}" for i in range(N)],
    "lighting": rng.choice(["day", "night", "dusk", "rain", "fog"], N, p=[0.4, 0.2, 0.15, 0.15, 0.1]),
    "angle_deg": rng.uniform(0, 45, N).round(1),
    "distance_m": rng.uniform(3, 50, N).round(1),
    "blur_score": rng.uniform(0, 1, N).round(3),
    "contrast": rng.uniform(0.1, 1.0, N).round(3),
    "ocr_confidence": rng.uniform(0.1, 1.0, N).round(3),
})

# Generate OCR success based on features (realistic model)
fail_prob = (
    0.1
    + 0.3 * (df["lighting"].isin(["night", "fog"])).astype(float)
    + 0.2 * (df["angle_deg"] > 30).astype(float)
    + 0.15 * (df["distance_m"] > 30).astype(float)
    + 0.25 * (df["blur_score"] > 0.7).astype(float)
    - 0.2 * df["contrast"]
)
fail_prob = np.clip(fail_prob, 0.05, 0.95)
df["ocr_success"] = rng.random(N) > fail_prob

success_rate = df["ocr_success"].mean()
print(f"Turn 1: Loaded {N:,} synthetic OCR results")
print(f"  Success rate: {success_rate:.1%}")
print(f"  Columns: {list(df.columns)}")
print(f"  By lighting: {df.groupby('lighting')['ocr_success'].mean().to_dict()}")
print(f"  Namespace: df ({df.memory_usage(deep=True).sum()//1024} KB)")
''',
    '''from sklearn.tree import DecisionTreeClassifier
from sklearn.model_selection import cross_val_score
import numpy as np

# Encode categorical features (df persists from Turn 1)
df_encoded = pd.get_dummies(df[["lighting", "angle_deg", "distance_m", "blur_score", "contrast"]], columns=["lighting"])
X = df_encoded.values
y = df["ocr_success"].values

# Train decision tree
tree = DecisionTreeClassifier(max_depth=5, min_samples_leaf=50, random_state=42)
scores = cross_val_score(tree, X, y, cv=5, scoring="accuracy")
tree.fit(X, y)

# Feature importance
importances = dict(zip(df_encoded.columns, tree.feature_importances_))
sorted_imp = sorted(importances.items(), key=lambda x: -x[1])

print(f"Turn 2: Failure Analysis (DecisionTree)")
print(f"  CV Accuracy: {scores.mean():.3f} ± {scores.std():.3f}")
print(f"  Feature importance:")
for feat, imp in sorted_imp[:8]:
    print(f"    {feat:<25} {imp:.4f}")

# Find failure-heavy segments
fail_segments = []
for lighting in ["night", "fog", "rain"]:
    mask = df["lighting"] == lighting
    rate = df.loc[mask, "ocr_success"].mean()
    if rate < 0.7:
        fail_segments.append((lighting, rate, mask.sum()))

print(f"  High-failure segments:")
for seg, rate, count in fail_segments:
    print(f"    {seg}: {rate:.1%} success ({count} samples)")
print(f"  Namespace: df, df_encoded, tree, X, y, fail_segments")
''',
    '''import numpy as np

# Simulate a fix: improve OCR for night/fog conditions
# (imagine we added IR illumination + contrast enhancement)
df_fixed = df.copy()
fix_mask = df_fixed["lighting"].isin(["night", "fog"])
fix_count = fix_mask.sum()

# The fix reduces failure probability by 40% for night/fog
current_failures = ~df_fixed.loc[fix_mask, "ocr_success"]
fixes_applied = current_failures & (rng.random(fix_count) < 0.4)
df_fixed.loc[fix_mask & ~df_fixed["ocr_success"], "ocr_success"] = fixes_applied[~df_fixed.loc[fix_mask, "ocr_success"]].values

old_rate = df["ocr_success"].mean()
new_rate = df_fixed["ocr_success"].mean()
delta = new_rate - old_rate

print(f"Turn 3: Fix Simulation (IR + contrast enhancement)")
print(f"  Targeted: {fix_count:,} night/fog samples")
print(f"  Before: {old_rate:.1%} | After: {new_rate:.1%} | Delta: +{delta:.1%}")
print()
print(f"  Per-condition improvement:")
for lighting in ["day", "night", "dusk", "rain", "fog"]:
    mask = df["lighting"] == lighting
    old = df.loc[mask, "ocr_success"].mean()
    new = df_fixed.loc[mask, "ocr_success"].mean()
    print(f"    {lighting:<8} {old:.1%} -> {new:.1%} ({'+'}{new-old:.1%})")
print(f"  Namespace: df, df_fixed, df_encoded, tree, X, y")
''',
    '''import numpy as np

# Check for regressions: did the fix hurt any subpopulation?
print(f"Turn 4: Regression Analysis")
print()

# Check by distance bins
bins = [(0, 10), (10, 20), (20, 30), (30, 50)]
print("  By distance range:")
regressions = []
for lo, hi in bins:
    mask = (df["distance_m"] >= lo) & (df["distance_m"] < hi)
    old = df.loc[mask, "ocr_success"].mean()
    new = df_fixed.loc[mask, "ocr_success"].mean()
    delta = new - old
    status = "REGRESSION" if delta < -0.01 else "OK"
    if delta < -0.01:
        regressions.append(f"distance {lo}-{hi}m")
    print(f"    {lo:>2}-{hi:<2}m: {old:.1%} -> {new:.1%} ({'+' if delta >= 0 else ''}{delta:.1%}) [{status}]")

# Check by angle bins
print("  By angle range:")
angle_bins = [(0, 15), (15, 30), (30, 45)]
for lo, hi in angle_bins:
    mask = (df["angle_deg"] >= lo) & (df["angle_deg"] < hi)
    old = df.loc[mask, "ocr_success"].mean()
    new = df_fixed.loc[mask, "ocr_success"].mean()
    delta = new - old
    status = "REGRESSION" if delta < -0.01 else "OK"
    if delta < -0.01:
        regressions.append(f"angle {lo}-{hi}°")
    print(f"    {lo:>2}-{hi:<2}°: {old:.1%} -> {new:.1%} ({'+' if delta >= 0 else ''}{delta:.1%}) [{status}]")

# Cross-condition check (lighting x distance)
print("  Cross-condition (lighting x distance):")
for lighting in ["day", "night", "fog"]:
    for lo, hi in [(0, 20), (20, 50)]:
        mask = (df["lighting"] == lighting) & (df["distance_m"] >= lo) & (df["distance_m"] < hi)
        if mask.sum() < 50:
            continue
        old = df.loc[mask, "ocr_success"].mean()
        new = df_fixed.loc[mask, "ocr_success"].mean()
        delta = new - old
        status = "REGRESSION" if delta < -0.01 else "OK"
        if delta < -0.01:
            regressions.append(f"{lighting} {lo}-{hi}m")
        print(f"    {lighting:<6} {lo}-{hi}m (n={mask.sum()}): {old:.1%} -> {new:.1%} [{status}]")

print()
if regressions:
    print(f"  REGRESSIONS FOUND: {', '.join(regressions)}")
else:
    print(f"  NO REGRESSIONS — fix is safe to deploy")
print(f"  Total namespace objects: {len([k for k in dir() if not k.startswith('_')])}")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_E1.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


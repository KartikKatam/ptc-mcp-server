TURNS = [
    '''import numpy as np
import pandas as pd

SEED = {seed}
rng = np.random.default_rng(SEED)
N = 5000

df = pd.DataFrame({
    "plate_width_px": rng.uniform(20, 300, N).round(1),
    "plate_height_px": rng.uniform(10, 150, N).round(1),
    "contrast": rng.uniform(0.05, 1.0, N).round(3),
    "blur": rng.uniform(0, 1, N).round(3),
    "lighting": rng.choice(["day", "night", "dusk", "rain"], N),
    "angle": rng.uniform(0, 45, N).round(1),
    "distance_m": rng.uniform(3, 50, N).round(1),
})

# Target: OCR character accuracy
noise = rng.normal(0, 0.05, N)
df["char_accuracy"] = np.clip(
    0.6 + 0.15 * (df["plate_width_px"] > 75).astype(float)
    + 0.1 * df["contrast"]
    - 0.15 * df["blur"]
    - 0.1 * (df["lighting"] == "night").astype(float)
    - 0.003 * df["angle"]
    + noise, 0, 1
).round(3)

print(f"Turn 1: Base dataset loaded — {len(df):,} rows")
print(f"  Columns: {list(df.columns)}")
print(f"  Target mean: {df['char_accuracy'].mean():.3f}")
print(f"  Memory: {df.memory_usage(deep=True).sum()//1024} KB")
''',
    '''import numpy as np

# Add derived features (using df from Turn 1)
df["aspect_ratio"] = (df["plate_width_px"] / df["plate_height_px"]).round(3)
df["area_px"] = (df["plate_width_px"] * df["plate_height_px"]).round(0)
df["is_night"] = (df["lighting"] == "night").astype(int)
df["is_rain"] = (df["lighting"] == "rain").astype(int)
df["high_angle"] = (df["angle"] > 30).astype(int)
df["close_range"] = (df["distance_m"] < 15).astype(int)
df["quality_score"] = (df["contrast"] * (1 - df["blur"])).round(3)

print(f"Turn 2: Feature engineering — {len(df.columns)} columns now")
print(f"  New features: aspect_ratio, area_px, is_night, is_rain, high_angle, close_range, quality_score")
print(f"  Correlations with target:")
numeric_cols = df.select_dtypes(include=[np.number]).columns
corrs = df[numeric_cols].corr()["char_accuracy"].drop("char_accuracy").sort_values(ascending=False)
for feat, corr in corrs.items():
    print(f"    {feat:<20} {corr:>7.3f}")
''',
    '''from sklearn.ensemble import GradientBoostingRegressor
from sklearn.model_selection import cross_val_score
import numpy as np

# Prepare features (using df with engineered features from Turn 2)
feature_cols = ["plate_width_px", "plate_height_px", "contrast", "blur", "angle",
                "distance_m", "aspect_ratio", "area_px", "is_night", "is_rain",
                "high_angle", "close_range", "quality_score"]
X = df[feature_cols].values
y = df["char_accuracy"].values

model = GradientBoostingRegressor(n_estimators=100, max_depth=4, random_state=42)
cv_scores = cross_val_score(model, X, y, cv=5, scoring="r2")
model.fit(X, y)

print(f"Turn 3: Model trained (GBR)")
print(f"  CV R²: {cv_scores.mean():.4f} ± {cv_scores.std():.4f}")
print(f"  Feature importance:")
for feat, imp in sorted(zip(feature_cols, model.feature_importances_), key=lambda x: -x[1]):
    print(f"    {feat:<20} {imp:.4f}")
''',
    '''from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
import numpy as np

# Evaluate on full dataset (using model and data from Turns 1-3)
y_pred = model.predict(X)
mae = mean_absolute_error(y, y_pred)
rmse = np.sqrt(mean_squared_error(y, y_pred))
r2 = r2_score(y, y_pred)

print(f"Turn 4: Evaluation")
print(f"  MAE: {mae:.4f} | RMSE: {rmse:.4f} | R²: {r2:.4f}")
print()

# Per-segment evaluation
for lighting in ["day", "night", "dusk", "rain"]:
    mask = df["lighting"] == lighting
    if mask.sum() > 0:
        seg_mae = mean_absolute_error(y[mask], y_pred[mask])
        seg_r2 = r2_score(y[mask], y_pred[mask])
        print(f"  {lighting:<8} MAE={seg_mae:.4f}  R²={seg_r2:.4f}  n={mask.sum()}")

# Error distribution
errors = np.abs(y - y_pred)
print(f"\\n  Error distribution:")
print(f"    P50: {np.percentile(errors, 50):.4f}")
print(f"    P90: {np.percentile(errors, 90):.4f}")
print(f"    P99: {np.percentile(errors, 99):.4f}")
''',
    '''import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import r2_score, mean_absolute_error

# Generate additional data
rng2 = np.random.default_rng(SEED + 1000)
N_NEW = 3000
df_new = pd.DataFrame({
    "plate_width_px": rng2.uniform(20, 300, N_NEW).round(1),
    "plate_height_px": rng2.uniform(10, 150, N_NEW).round(1),
    "contrast": rng2.uniform(0.05, 1.0, N_NEW).round(3),
    "blur": rng2.uniform(0, 1, N_NEW).round(3),
    "lighting": rng2.choice(["day", "night", "dusk", "rain"], N_NEW),
    "angle": rng2.uniform(0, 45, N_NEW).round(1),
    "distance_m": rng2.uniform(3, 50, N_NEW).round(1),
})
noise = rng2.normal(0, 0.05, N_NEW)
df_new["char_accuracy"] = np.clip(
    0.6 + 0.15 * (df_new["plate_width_px"] > 75).astype(float)
    + 0.1 * df_new["contrast"] - 0.15 * df_new["blur"]
    - 0.1 * (df_new["lighting"] == "night").astype(float)
    - 0.003 * df_new["angle"] + noise, 0, 1
).round(3)

# Add derived features
df_new["aspect_ratio"] = (df_new["plate_width_px"] / df_new["plate_height_px"]).round(3)
df_new["area_px"] = (df_new["plate_width_px"] * df_new["plate_height_px"]).round(0)
df_new["is_night"] = (df_new["lighting"] == "night").astype(int)
df_new["is_rain"] = (df_new["lighting"] == "rain").astype(int)
df_new["high_angle"] = (df_new["angle"] > 30).astype(int)
df_new["close_range"] = (df_new["distance_m"] < 15).astype(int)
df_new["quality_score"] = (df_new["contrast"] * (1 - df_new["blur"])).round(3)

# Combine and retrain
df_combined = pd.concat([df, df_new], ignore_index=True)
X_combined = df_combined[feature_cols].values
y_combined = df_combined["char_accuracy"].values

model_v2 = GradientBoostingRegressor(n_estimators=100, max_depth=4, random_state=42)
model_v2.fit(X_combined, y_combined)

# Compare v1 vs v2 on new data
X_new = df_new[feature_cols].values
y_new = df_new["char_accuracy"].values
pred_v1 = model.predict(X_new)
pred_v2 = model_v2.predict(X_new)

print(f"Turn 5: Retrain with +{N_NEW:,} samples ({len(df_combined):,} total)")
print()
print(f"  Model v1 on new data: MAE={mean_absolute_error(y_new, pred_v1):.4f}, R²={r2_score(y_new, pred_v1):.4f}")
print(f"  Model v2 on new data: MAE={mean_absolute_error(y_new, pred_v2):.4f}, R²={r2_score(y_new, pred_v2):.4f}")
print()
print(f"  Improvement: {'YES' if r2_score(y_new, pred_v2) > r2_score(y_new, pred_v1) else 'NO'}")
print(f"  Total namespace objects active: df, df_new, df_combined, model, model_v2, X, y, ...")
print(f"  Combined memory: ~{(df_combined.memory_usage(deep=True).sum() + df.memory_usage(deep=True).sum()) // 1024} KB")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_E3.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


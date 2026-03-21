TURNS = [
    '''import numpy as np
import pandas as pd

SEED = {seed}
rng = np.random.default_rng(SEED)

# Generate synthetic dataset with deliberate quality issues
N = 5000
data = {
    "user_id": [f"U{i:04d}" for i in range(N)],
    "timestamp": pd.date_range("2024-01-01", periods=N, freq="h"),
    "category": rng.choice(["electronics", "clothing", "food", "books", "sports"], N),
    "amount": np.round(rng.lognormal(3, 1, N), 2),
    "quantity": rng.integers(1, 20, N),
    "rating": np.round(rng.uniform(1, 5, N), 1),
    "country": rng.choice(["US", "UK", "DE", "JP", "BR", "IN"], N),
}

df = pd.DataFrame(data)

# Inject quality issues
null_mask = rng.random(N) < 0.03
df.loc[null_mask, "rating"] = np.nan

# Inject outliers in amount
outlier_mask = rng.random(N) < 0.02
df.loc[outlier_mask, "amount"] = rng.uniform(10000, 100000, outlier_mask.sum())

# Inject type inconsistency (string in numeric)
df.loc[rng.integers(0, N, 5), "quantity"] = -1

print(f"Dataset: {len(df)} rows, {len(df.columns)} columns")
print(f"  Columns: {list(df.columns)}")
print(f"  Types: {dict(df.dtypes.astype(str))}")
print(f"  Memory: {df.memory_usage(deep=True).sum() // 1024} KB")
print(f"  Data in namespace: df")
''',
    '''# df persists from Turn 1
import numpy as np

# Quality audit
quality = {}
for col in df.columns:
    nulls = df[col].isna().sum()
    quality[col] = {"nulls": int(nulls), "null_pct": round(nulls / len(df) * 100, 1)}

# Numeric outlier detection (IQR method)
numeric_cols = df.select_dtypes(include=[np.number]).columns
outlier_counts = {}
for col in numeric_cols:
    q1, q3 = df[col].quantile([0.25, 0.75])
    iqr = q3 - q1
    lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    outliers = ((df[col] < lower) | (df[col] > upper)).sum()
    outlier_counts[col] = int(outliers)

# Negative quantities (data issue)
neg_qty = (df["quantity"] < 0).sum()

print(f"Quality audit:")
print(f"  Null values: {sum(v['nulls'] for v in quality.values())} total")
for col, q in quality.items():
    if q["nulls"] > 0:
        print(f"    {col}: {q['nulls']} nulls ({q['null_pct']}%)")
print(f"  Outliers (IQR): {outlier_counts}")
print(f"  Invalid quantities (<0): {neg_qty}")
print(f"  Overall quality score: {(1 - sum(v['nulls'] for v in quality.values()) / (len(df) * len(df.columns))) * 100:.1f}%")
''',
    '''# df, quality, outlier_counts persist from Turns 1-2
import numpy as np

# Correlation analysis
corr = df[["amount", "quantity", "rating"]].corr()

# Category analysis
cat_stats = df.groupby("category").agg(
    mean_amount=("amount", "mean"),
    mean_rating=("rating", "mean"),
    count=("user_id", "count"),
).round(2)

# Country analysis
country_stats = df.groupby("country").agg(
    total_amount=("amount", "sum"),
    avg_quantity=("quantity", "mean"),
    n_orders=("user_id", "count"),
).round(2)

print(f"Correlation matrix:")
for col in corr.columns:
    vals = " ".join(f"{corr.loc[col, c]:>6.3f}" for c in corr.columns)
    print(f"  {col:>10}: {vals}")

print(f"\\nCategory breakdown:")
for cat in cat_stats.index:
    row = cat_stats.loc[cat]
    print(f"  {cat}: avg=${row['mean_amount']:.0f}, rating={row['mean_rating']:.1f}, n={int(row['count'])}")

print(f"\\nTop countries by revenue:")
top = country_stats.sort_values("total_amount", ascending=False)
for country in top.index[:3]:
    row = top.loc[country]
    print(f"  {country}: ${row['total_amount']:,.0f} ({int(row['n_orders'])} orders)")

print(f"\\nRecommendation: Fix {sum(v['nulls'] for v in quality.values())} nulls in rating, investigate {outlier_counts.get('amount', 0)} amount outliers")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_H11.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


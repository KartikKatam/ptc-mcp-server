TASK_CODE = '''import numpy as np
import cv2

SEED = {seed}
rng = np.random.default_rng(SEED)
H, W = 200, 400  # Simulated plate image

# Generate base plate image (text-like pattern)
base = np.zeros((H, W), dtype=np.uint8)
# Simulate plate background
base[:] = 200
# Add "text" regions (darker rectangles simulating characters)
for i in range(7):
    x = 30 + i * 50
    y = 50
    base[y:y+100, x:x+35] = rng.integers(20, 60)

# 5 lighting conditions
conditions = {
    "daylight": lambda img: np.clip(img * 1.0 + rng.normal(0, 5, img.shape), 0, 255).astype(np.uint8),
    "overcast": lambda img: np.clip(img * 0.7 + rng.normal(0, 8, img.shape), 0, 255).astype(np.uint8),
    "night": lambda img: np.clip(img * 0.2 + rng.normal(0, 15, img.shape), 0, 255).astype(np.uint8),
    "backlit": lambda img: np.clip(img * 0.4 + 80 + rng.normal(0, 10, img.shape), 0, 255).astype(np.uint8),
    "glare": lambda img: np.clip(
        np.where(
            ((np.arange(W) - W//3)**2 + (np.arange(H)[:, None] - H//2)**2) < 5000,
            255,
            img * 0.9
        ) + rng.normal(0, 5, img.shape), 0, 255
    ).astype(np.uint8),
}

# 5 preprocessing pipelines
def pipeline_raw(img):
    return img

def pipeline_clahe(img):
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    return clahe.apply(img)

def pipeline_adaptive_thresh(img):
    blurred = cv2.GaussianBlur(img, (5, 5), 0)
    return cv2.adaptiveThreshold(blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2)

def pipeline_morphological(img):
    clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(4, 4))
    enhanced = clahe.apply(img)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    return cv2.morphologyEx(enhanced, cv2.MORPH_CLOSE, kernel)

def pipeline_unsharp(img):
    blurred = cv2.GaussianBlur(img, (0, 0), 3)
    return cv2.addWeighted(img, 1.5, blurred, -0.5, 0)

pipelines = {
    "raw": pipeline_raw,
    "CLAHE": pipeline_clahe,
    "adaptive_thresh": pipeline_adaptive_thresh,
    "morphological": pipeline_morphological,
    "unsharp_mask": pipeline_unsharp,
}

def measure_contrast(img):
    return float(img.std())

def measure_sharpness(img):
    return float(cv2.Laplacian(img, cv2.CV_64F).var())

# Run all combinations
print(f"Image Preprocessing Pipeline Comparison")
print(f"  Image size: {W}x{H}")
print(f"  Conditions: {len(conditions)} | Pipelines: {len(pipelines)}")
print()

results = {}
header = f"{'Condition':<12} {'Pipeline':<18} {'Contrast':>10} {'Sharpness':>10}"
print(header)
print("-" * len(header))

best_per_condition = {}
for cond_name, cond_fn in conditions.items():
    degraded = cond_fn(base.copy())
    best_score = -1
    best_pipeline = ""

    for pipe_name, pipe_fn in pipelines.items():
        processed = pipe_fn(degraded)
        contrast = measure_contrast(processed)
        sharpness = measure_sharpness(processed)
        # Combined score (normalized)
        score = contrast * 0.4 + min(sharpness, 5000) / 5000 * 100 * 0.6
        results[(cond_name, pipe_name)] = {"contrast": contrast, "sharpness": sharpness, "score": score}
        print(f"{cond_name:<12} {pipe_name:<18} {contrast:>10.1f} {sharpness:>10.1f}")

        if score > best_score:
            best_score = score
            best_pipeline = pipe_name

    best_per_condition[cond_name] = best_pipeline
    print()

print("Recommendations:")
for cond, pipe in best_per_condition.items():
    r = results[(cond, pipe)]
    print(f"  {cond}: use {pipe} (contrast={r['contrast']:.1f}, sharpness={r['sharpness']:.1f})")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_D4.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


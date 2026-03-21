TASK_CODE = '''import numpy as np

# Camera intrinsics (typical 1080p IP camera)
focal_length_mm = 6.0
sensor_width_mm = 6.17  # 1/2.7" sensor
sensor_height_mm = 4.55
image_width_px = 1920
image_height_px = 1080

# License plate dimensions (US standard)
plate_width_m = 0.3048  # 12 inches
plate_height_m = 0.1524  # 6 inches

# Minimum readable pixels (industry standard for ALPR)
min_plate_width_px = 75  # Minimum for reliable OCR

# Compute focal length in pixels
fx = focal_length_mm * image_width_px / sensor_width_mm
fy = focal_length_mm * image_height_px / sensor_height_mm

print(f"Camera Calibration — License Plate Detection Range")
print(f"  Focal length: {focal_length_mm}mm -> fx={fx:.1f}px, fy={fy:.1f}px")
print(f"  Sensor: {sensor_width_mm}x{sensor_height_mm}mm ({image_width_px}x{image_height_px})")
print(f"  Plate: {plate_width_m*100:.0f}x{plate_height_m*100:.0f}cm")
print(f"  Min readable width: {min_plate_width_px}px")
print()

distances = [5, 10, 15, 20, 25, 30, 40, 50, 60, 75, 100]
print(f"{'Distance':>10} {'Plate Width':>12} {'Plate Height':>13} {'Readable':>10} {'FOV Width':>10}")
print(f"{'(m)':>10} {'(px)':>12} {'(px)':>13} {'':>10} {'(m)':>10}")
print("-" * 60)

max_readable_distance = 0
for d in distances:
    # Plate projection: px = focal_px * real_size / distance
    plate_w_px = fx * plate_width_m / d
    plate_h_px = fy * plate_height_m / d

    # FOV at this distance
    fov_width_m = d * sensor_width_mm / focal_length_mm

    readable = "YES" if plate_w_px >= min_plate_width_px else "no"
    if plate_w_px >= min_plate_width_px:
        max_readable_distance = d

    print(f"{d:>10} {plate_w_px:>12.1f} {plate_h_px:>13.1f} {readable:>10} {fov_width_m:>10.1f}")

print()
print(f"Maximum readable distance: {max_readable_distance}m")

# Analytical solution: d_max = fx * plate_width / min_pixels
d_max_analytical = fx * plate_width_m / min_plate_width_px
print(f"Analytical max distance: {d_max_analytical:.1f}m")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_D1.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


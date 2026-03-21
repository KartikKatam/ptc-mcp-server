TASK_CODE = '''import numpy as np
import cv2

# Real-world plate corners (US plate: 30.48 x 15.24 cm)
plate_w = 0.3048
plate_h = 0.1524
obj_pts = np.array([
    [0, 0, 0],
    [plate_w, 0, 0],
    [plate_w, plate_h, 0],
    [0, plate_h, 0],
], dtype=np.float64)

# Simulated image points (as if camera sees plate at ~10m, slightly rotated)
img_pts = np.array([
    [850, 480],
    [1070, 485],
    [1065, 545],
    [855, 540],
], dtype=np.float64)

# Camera intrinsics (same as D1)
fx = 1866.5
fy = 1425.3
cx = 960.0
cy = 540.0
camera_matrix = np.array([
    [fx, 0, cx],
    [0, fy, cy],
    [0, 0, 1],
], dtype=np.float64)
dist_coeffs = np.zeros(5)

# 1. Homography
H, mask = cv2.findHomography(obj_pts[:, :2].astype(np.float32),
                              img_pts.astype(np.float32))
print("Homography Matrix:")
for row in H:
    print(f"  [{row[0]:>10.4f} {row[1]:>10.4f} {row[2]:>10.4f}]")
print()

# 2. Pose estimation (solvePnP)
success, rvec, tvec = cv2.solvePnP(
    obj_pts, img_pts, camera_matrix, dist_coeffs,
    flags=cv2.SOLVEPNP_ITERATIVE,
)

if success:
    # Convert rotation vector to matrix and Euler angles
    R, _ = cv2.Rodrigues(rvec)
    euler_y = np.degrees(np.arctan2(R[0, 2], R[2, 2]))
    euler_x = np.degrees(np.arctan2(-R[1, 2], np.sqrt(R[0, 2]**2 + R[2, 2]**2)))
    euler_z = np.degrees(np.arctan2(R[1, 0], R[1, 1]))

    distance = np.linalg.norm(tvec)

    print(f"Pose Estimation:")
    print(f"  Translation: [{tvec[0,0]:.4f}, {tvec[1,0]:.4f}, {tvec[2,0]:.4f}]")
    print(f"  Distance: {distance:.3f}m")
    print(f"  Rotation (Euler): yaw={euler_y:.1f}°, pitch={euler_x:.1f}°, roll={euler_z:.1f}°")
    print()

    # 3. Reprojection error
    proj_pts, _ = cv2.projectPoints(obj_pts, rvec, tvec, camera_matrix, dist_coeffs)
    proj_pts = proj_pts.reshape(-1, 2)
    errors = np.linalg.norm(proj_pts - img_pts, axis=1)

    print(f"Reprojection Error:")
    for i, (orig, proj, err) in enumerate(zip(img_pts, proj_pts, errors)):
        print(f"  Corner {i}: orig=({orig[0]:.1f},{orig[1]:.1f}) proj=({proj[0]:.1f},{proj[1]:.1f}) err={err:.2f}px")
    print(f"  Mean: {errors.mean():.3f}px | Max: {errors.max():.3f}px")
    print()

    # 4. Perspective distortion analysis
    widths = [np.linalg.norm(img_pts[1] - img_pts[0]), np.linalg.norm(img_pts[2] - img_pts[3])]
    heights = [np.linalg.norm(img_pts[3] - img_pts[0]), np.linalg.norm(img_pts[2] - img_pts[1])]
    print(f"Perspective Distortion:")
    print(f"  Top width: {widths[0]:.1f}px, Bottom width: {widths[1]:.1f}px")
    print(f"  Left height: {heights[0]:.1f}px, Right height: {heights[1]:.1f}px")
    print(f"  Width ratio: {max(widths)/min(widths):.3f}")
    print(f"  Height ratio: {max(heights)/min(heights):.3f}")
else:
    print("ERROR: solvePnP failed")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_D3.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


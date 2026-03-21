TASK_CODE = '''import numpy as np

SEED = {seed}
rng = np.random.default_rng(SEED)
N_FRAMES = 90
DT = 1.0 / 30  # 30 FPS

# True vehicle trajectory: constant velocity with slight curve
true_x = np.zeros(N_FRAMES)
true_y = np.zeros(N_FRAMES)
true_vx = 5.0  # m/s
true_vy = 0.0
for i in range(1, N_FRAMES):
    true_vy += 0.02 * np.sin(i * 0.1)  # Slight curve
    true_x[i] = true_x[i-1] + true_vx * DT
    true_y[i] = true_y[i-1] + true_vy * DT

# Noisy measurements (detection bounding box center)
meas_noise_std = 2.0  # pixels -> ~0.5m at typical distance
meas_x = true_x + rng.normal(0, meas_noise_std, N_FRAMES)
meas_y = true_y + rng.normal(0, meas_noise_std, N_FRAMES)

# EKF: state = [x, y, vx, vy], measurement = [x, y]
# State transition: x' = x + vx*dt, y' = y + vy*dt
F = np.array([
    [1, 0, DT, 0],
    [0, 1, 0, DT],
    [0, 0, 1, 0],
    [0, 0, 0, 1],
])
H = np.array([
    [1, 0, 0, 0],
    [0, 1, 0, 0],
])
Q = np.diag([0.1, 0.1, 0.5, 0.5])  # Process noise
R = np.diag([meas_noise_std**2, meas_noise_std**2])  # Measurement noise

# Initialize
x_est = np.array([meas_x[0], meas_y[0], 0.0, 0.0])
P = np.eye(4) * 10

ekf_x = np.zeros(N_FRAMES)
ekf_y = np.zeros(N_FRAMES)
ekf_x[0] = x_est[0]
ekf_y[0] = x_est[1]
innovations = []

for i in range(1, N_FRAMES):
    # Predict
    x_pred = F @ x_est
    P_pred = F @ P @ F.T + Q

    # Update
    z = np.array([meas_x[i], meas_y[i]])
    y_innov = z - H @ x_pred
    innovations.append(np.linalg.norm(y_innov))
    S = H @ P_pred @ H.T + R
    K = P_pred @ H.T @ np.linalg.inv(S)
    x_est = x_pred + K @ y_innov
    P = (np.eye(4) - K @ H) @ P_pred

    ekf_x[i] = x_est[0]
    ekf_y[i] = x_est[1]

# Error statistics
raw_error = np.sqrt((meas_x - true_x)**2 + (meas_y - true_y)**2)
ekf_error = np.sqrt((ekf_x - true_x)**2 + (ekf_y - true_y)**2)

print(f"EKF Simulation: {N_FRAMES} frames, {1/DT:.0f} FPS")
print()
print(f"  Raw measurement error:")
print(f"    Mean: {raw_error.mean():.3f}m | Std: {raw_error.std():.3f}m")
print(f"    Max: {raw_error.max():.3f}m | P95: {np.percentile(raw_error, 95):.3f}m")
print()
print(f"  EKF filtered error:")
print(f"    Mean: {ekf_error.mean():.3f}m | Std: {ekf_error.std():.3f}m")
print(f"    Max: {ekf_error.max():.3f}m | P95: {np.percentile(ekf_error, 95):.3f}m")
print()
print(f"  Error reduction: {(1 - ekf_error.mean()/raw_error.mean())*100:.1f}%")
print(f"  Max error reduction: {(1 - ekf_error.max()/raw_error.max())*100:.1f}%")
print()
print(f"  Innovation statistics (should be ~measurement noise):")
print(f"    Mean: {np.mean(innovations):.3f} | Std: {np.std(innovations):.3f}")
print()
print(f"  Velocity estimation (final):")
print(f"    True: vx={true_vx:.2f}, vy={true_vy:.4f}")
print(f"    EKF:  vx={x_est[2]:.2f}, vy={x_est[3]:.4f}")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_D2.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


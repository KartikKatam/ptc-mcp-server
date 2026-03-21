TASK_CODE = '''import numpy as np

# ParseQ-S architecture definition (ViT-based OCR model)
# Based on public architecture: patch_size=8, embed_dim=384, depth=12, heads=6
config = {
    "name": "ParseQ-S",
    "input_size": (3, 32, 128),  # C, H, W
    "patch_size": 8,
    "embed_dim": 384,
    "depth": 12,
    "num_heads": 6,
    "mlp_ratio": 4.0,
    "vocab_size": 94,  # ASCII printable
    "max_seq_len": 26,
    "decoder_layers": 1,
}

C, H, W = config["input_size"]
P = config["patch_size"]
D = config["embed_dim"]
L = config["depth"]
heads = config["num_heads"]
mlp_dim = int(D * config["mlp_ratio"])
n_patches = (H // P) * (W // P)
seq_len = config["max_seq_len"]
vocab = config["vocab_size"]

# Parameter count
params = {}
# Patch embedding: Conv2d(3, D, P, P)
params["patch_embed"] = C * D * P * P + D
# Position embedding
params["pos_embed"] = n_patches * D
# Transformer blocks
params["attention"] = L * (4 * D * D + 4 * D)  # QKV + output projections
params["mlp"] = L * (D * mlp_dim + mlp_dim + mlp_dim * D + D)
params["layernorm"] = L * 2 * (2 * D)  # 2 LN per block
# Decoder
params["decoder"] = vocab * D + D * seq_len + seq_len * D * vocab

total_params = sum(params.values())

# FLOP estimation
flops = {}
# Patch embedding
flops["patch_embed"] = 2 * C * D * P * P * n_patches
# Self-attention per layer
flops_per_attn = 2 * n_patches * D * 3 * D + 2 * n_patches * n_patches * D + 2 * n_patches * D * D
flops["attention"] = L * flops_per_attn
# MLP per layer
flops["mlp"] = L * (2 * n_patches * D * mlp_dim + 2 * n_patches * mlp_dim * D)
# Layer norms
flops["layernorm"] = L * 2 * (2 * n_patches * D)
# Decoder
flops["decoder"] = 2 * seq_len * vocab * D

total_flops = sum(flops.values())
gflops = total_flops / 1e9

# Memory estimation (fp32)
mem_params_mb = total_params * 4 / (1024**2)
# Activation memory (rough: largest intermediate tensor)
act_tokens = n_patches
mem_activations_mb = L * act_tokens * D * 4 * 4 / (1024**2)  # 4 intermediate tensors
total_mem_mb = mem_params_mb + mem_activations_mb

# Hardware latency estimation (theoretical peak throughput)
hardware = {
    "RTX 3060 (12GB)":    {"tflops": 12.7, "mem_bw_gbs": 360},
    "RTX 4090 (24GB)":    {"tflops": 82.6, "mem_bw_gbs": 1008},
    "Jetson Orin Nano":   {"tflops": 3.6,  "mem_bw_gbs": 68},
    "Apple M2 (GPU)":     {"tflops": 3.6,  "mem_bw_gbs": 100},
    "Intel i7-13700K":    {"tflops": 0.8,  "mem_bw_gbs": 89},
}

print(f"ParseQ-S Architecture Analysis")
print(f"  Input: {C}x{H}x{W} | Patches: {n_patches} ({H//P}x{W//P})")
print(f"  Embed dim: {D} | Layers: {L} | Heads: {heads}")
print()
print(f"  Parameters:")
for name, count in sorted(params.items(), key=lambda x: -x[1]):
    print(f"    {name:<15} {count:>12,} ({count/total_params*100:>5.1f}%)")
print(f"    {'TOTAL':<15} {total_params:>12,} ({total_params/1e6:.1f}M)")
print()
print(f"  FLOPs:")
for name, count in sorted(flops.items(), key=lambda x: -x[1]):
    print(f"    {name:<15} {count:>15,} ({count/total_flops*100:>5.1f}%)")
print(f"    {'TOTAL':<15} {total_flops:>15,} ({gflops:.2f} GFLOPs)")
print()
print(f"  Memory:")
print(f"    Parameters: {mem_params_mb:.1f} MB")
print(f"    Activations: {mem_activations_mb:.1f} MB")
print(f"    Total: {total_mem_mb:.1f} MB")
print()
print(f"  Estimated Latency (batch=1, fp32):")
for hw_name, hw in hardware.items():
    # Compute-bound: flops / peak_throughput
    compute_ms = total_flops / (hw["tflops"] * 1e12) * 1000
    # Memory-bound: params_bytes / bandwidth
    memory_ms = total_params * 4 / (hw["mem_bw_gbs"] * 1e9) * 1000
    latency_ms = max(compute_ms, memory_ms)
    fps = 1000 / latency_ms if latency_ms > 0 else 0
    print(f"    {hw_name:<22} {latency_ms:>6.2f}ms ({fps:>6.0f} FPS) [{'compute' if compute_ms > memory_ms else 'memory'}-bound]")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_D5.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


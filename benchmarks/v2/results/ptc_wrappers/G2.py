TASK_CODE = '''import sys

sizes = [1000, 10000, 50000, 65000, 100000, 200000]
results = []

for target_size in sizes:
    # Generate output of target size
    chunk = "x" * 100 + "\\n"
    lines_needed = target_size // len(chunk) + 1
    output = chunk * lines_needed
    output = output[:target_size]

    # We can't directly test truncation from inside — we'll measure what we generate
    # and the agent will compare input vs received output
    results.append({
        "target_chars": target_size,
        "actual_chars": len(output),
    })

# Print a manageable summary instead of the huge outputs
print("Output Truncation Test")
print(f"  PTC max_output_bytes config: 65536")
print()
print("  Test plan (agent should run each separately and measure received output):")
for r in results:
    print(f"    Generate {r['target_chars']:>7,} chars — expect {'truncated' if r['target_chars'] > 65536 else 'full'}")

# Actually generate a known-size output to test truncation
marker = "===END_MARKER==="
# Generate ~70K chars to test truncation
big_output = "A" * 70000 + "\\n" + marker
print(big_output)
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_G2.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


TASK_CODE = '''import os
import tiktoken

enc = tiktoken.get_encoding("cl100k_base")

file_tokens = []
type_totals = {}

for root, dirs, files in os.walk("/workspace/benchmark-workspace"):
    dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ('__pycache__', 'node_modules', '.git', '.venv', 'venv')]
    for fname in files:
        fpath = os.path.join(root, fname)
        rel = os.path.relpath(fpath, "/workspace/benchmark-workspace")
        ext = os.path.splitext(fname)[1] or "(none)"
        try:
            content = open(fpath, errors='replace').read()
            tokens = len(enc.encode(content))
        except Exception:
            continue
        file_tokens.append((rel, tokens, ext))
        type_totals[ext] = type_totals.get(ext, 0) + tokens

file_tokens.sort(key=lambda x: -x[1])
total = sum(t for _, t, _ in file_tokens)

print(f"Token Budget Analysis (cl100k_base)")
print(f"  Total files: {len(file_tokens)} | Total tokens: {total:,}")
print()
print("  Top 20 most expensive files:")
for i, (path, tokens, _) in enumerate(file_tokens[:20], 1):
    pct = tokens / total * 100 if total else 0
    print(f"    {i:>2}. {tokens:>8,} ({pct:>5.1f}%) — {path}")

print()
print("  Totals by file type:")
for ext, count in sorted(type_totals.items(), key=lambda x: -x[1])[:15]:
    pct = count / total * 100 if total else 0
    print(f"    {ext:<10} {count:>8,} tokens ({pct:>5.1f}%)")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_A7.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


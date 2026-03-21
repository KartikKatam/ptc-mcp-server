TASK_CODE = '''import ast, os
from collections import defaultdict

# Profile all functions by AST complexity metrics
profiles = []
for root, dirs, fnames in os.walk("/workspace/benchmark-workspace"):
    dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ('__pycache__', 'venv', '.venv')]
    for fname in fnames:
        if not fname.endswith('.py'):
            continue
        fpath = os.path.join(root, fname)
        rel = os.path.relpath(fpath, "/workspace/benchmark-workspace")
        try:
            source = open(fpath).read()
            tree = ast.parse(source)
        except Exception:
            continue

        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            end = getattr(node, 'end_lineno', node.lineno + 10)
            loc = end - node.lineno + 1
            if loc < 5:
                continue

            # Complexity metrics
            n_branches = sum(1 for n in ast.walk(node) if isinstance(n, (ast.If, ast.For, ast.While, ast.Try, ast.ExceptHandler)))
            n_calls = sum(1 for n in ast.walk(node) if isinstance(n, ast.Call))
            n_nested = 0
            for n in ast.walk(node):
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n is not node:
                    n_nested += 1
            n_returns = sum(1 for n in ast.walk(node) if isinstance(n, ast.Return))

            # Composite complexity score
            complexity = loc * 0.3 + n_branches * 3 + n_calls * 0.5 + n_nested * 5
            profiles.append({
                "file": rel, "func": node.name, "line": node.lineno,
                "loc": loc, "branches": n_branches, "calls": n_calls,
                "nested": n_nested, "returns": n_returns,
                "complexity": round(complexity, 1),
            })

profiles.sort(key=lambda x: -x["complexity"])
total_funcs = len(profiles)
high_complexity = [p for p in profiles if p["complexity"] > 50]

print(f"Performance profile: {total_funcs} functions analyzed")
print(f"  High complexity (>50): {len(high_complexity)}")
print()
print(f"Top 10 bottlenecks:")
for p in profiles[:10]:
    print(f"  {p['file']}::{p['func']}() L{p['line']} — score={p['complexity']} "
          f"({p['loc']} LOC, {p['branches']} branches, {p['calls']} calls)")

# Module-level hotspots
module_complexity = defaultdict(float)
for p in profiles:
    mod = p["file"].split("/")[0] if "/" in p["file"] else "(root)"
    module_complexity[mod] += p["complexity"]

print(f"\\nModule complexity hotspots:")
for mod, total in sorted(module_complexity.items(), key=lambda x: -x[1])[:5]:
    print(f"  {mod}: total_complexity={total:.0f}")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_H12.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


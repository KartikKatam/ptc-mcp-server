TASK_CODE = '''import ast, os
from collections import defaultdict

smells = []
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

            # God function: >80 LOC
            if loc > 80:
                smells.append(("god_function", rel, node.name, node.lineno, loc,
                    f"{loc} LOC — split into smaller functions"))

            # Deep nesting: count max indent depth
            _max_depth = [0]
            def count_depth(n, depth=0):
                _max_depth[0] = max(_max_depth[0], depth)
                for child in ast.iter_child_nodes(n):
                    if isinstance(child, (ast.If, ast.For, ast.While, ast.With, ast.Try)):
                        count_depth(child, depth + 1)
            count_depth(node)
            max_depth = _max_depth[0]
            if max_depth > 4:
                smells.append(("deep_nesting", rel, node.name, node.lineno, max_depth,
                    f"depth={max_depth} — extract conditions or use early return"))

            # Too many parameters
            n_params = len(node.args.args) + len(node.args.kwonlyargs)
            if n_params > 6:
                smells.append(("too_many_params", rel, node.name, node.lineno, n_params,
                    f"{n_params} params — use dataclass or config object"))

        # File-level: too many classes
        classes = [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
        if len(classes) > 5:
            smells.append(("file_too_large", rel, "", 0, len(classes),
                f"{len(classes)} classes — split into separate modules"))

# Sort by impact (god functions first, then deep nesting)
priority = {"god_function": 0, "deep_nesting": 1, "too_many_params": 2, "file_too_large": 3}
smells.sort(key=lambda s: (priority.get(s[0], 99), -s[4]))

print(f"Refactoring analysis: {len(smells)} code smells found")
by_type = defaultdict(int)
for s in smells:
    by_type[s[0]] += 1
print(f"  By type: {dict(by_type)}")
print()

print(f"Top 10 refactoring priorities:")
for smell_type, fpath, func, line, metric, desc in smells[:10]:
    loc = f"{fpath}::{func}() L{line}" if func else f"{fpath}"
    print(f"  [{smell_type}] {loc} — {desc}")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_H14.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


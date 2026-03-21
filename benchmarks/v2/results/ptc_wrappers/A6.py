TASK_CODE = '''import os, ast

SYMBOL = "BenchmarkTask"
results = {"definitions": [], "imports": [], "usages": []}

for root, dirs, files in os.walk("/workspace/benchmark-workspace"):
    dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ('__pycache__', 'node_modules', '.git', '.venv', 'venv')]
    for fname in files:
        if not fname.endswith('.py'):
            continue
        fpath = os.path.join(root, fname)
        rel = os.path.relpath(fpath, "/workspace/benchmark-workspace")
        try:
            source = open(fpath).read()
            tree = ast.parse(source)
        except (SyntaxError, UnicodeDecodeError):
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name == SYMBOL:
                results["definitions"].append({"file": rel, "line": node.lineno, "type": "class"})
            elif isinstance(node, ast.FunctionDef) and node.name == SYMBOL:
                results["definitions"].append({"file": rel, "line": node.lineno, "type": "function"})
            elif isinstance(node, ast.ImportFrom):
                for alias in (node.names or []):
                    if alias.name == SYMBOL or (alias.asname and alias.asname == SYMBOL):
                        results["imports"].append({"file": rel, "line": node.lineno, "from": node.module or ""})
            elif isinstance(node, ast.Name) and node.id == SYMBOL:
                results["usages"].append({"file": rel, "line": node.lineno})
            elif isinstance(node, ast.Attribute) and node.attr == SYMBOL:
                results["usages"].append({"file": rel, "line": node.lineno, "via_attr": True})

print(f"Refactoring Impact: '{SYMBOL}'")
print(f"  Definitions: {len(results['definitions'])}")
for d in results['definitions']:
    print(f"    {d['file']}:{d['line']} ({d['type']})")
print(f"  Imports: {len(results['imports'])}")
for imp in results['imports']:
    print(f"    {imp['file']}:{imp['line']} from {imp['from']}")
print(f"  Usages: {len(results['usages'])}")
for u in results['usages'][:20]:
    print(f"    {u['file']}:{u['line']}")
if len(results['usages']) > 20:
    print(f"    ... and {len(results['usages']) - 20} more")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_A6.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


TURNS = [
    '''import ast, os

# Scan all public API for documentation coverage
documented = 0
undocumented = []
total_public = 0

for root, dirs, fnames in os.walk("/workspace/benchmark-workspace"):
    dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ('__pycache__', 'venv', '.venv')]
    for fname in fnames:
        if not fname.endswith('.py'):
            continue
        fpath = os.path.join(root, fname)
        rel = os.path.relpath(fpath, "/workspace/benchmark-workspace")
        try:
            tree = ast.parse(open(fpath).read())
        except Exception:
            continue

        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name.startswith('_'):
                    continue  # skip private
                total_public += 1
                has_docstring = (isinstance(node.body[0], ast.Expr) and
                    isinstance(node.body[0].value, (ast.Constant, ast.Str)))
                end = getattr(node, 'end_lineno', node.lineno + 5)
                loc = end - node.lineno + 1
                n_params = len(node.args.args) + len(node.args.kwonlyargs)
                has_types = any(a.annotation for a in node.args.args)
                if has_docstring:
                    documented += 1
                else:
                    undocumented.append({
                        "file": rel, "name": node.name, "line": node.lineno,
                        "loc": loc, "params": n_params, "has_types": has_types,
                        "kind": "function",
                    })

            elif isinstance(node, ast.ClassDef):
                if node.name.startswith('_'):
                    continue
                total_public += 1
                has_docstring = (node.body and isinstance(node.body[0], ast.Expr) and
                    isinstance(node.body[0].value, (ast.Constant, ast.Str)))
                n_methods = sum(1 for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)))
                if has_docstring:
                    documented += 1
                else:
                    undocumented.append({
                        "file": rel, "name": node.name, "line": node.lineno,
                        "loc": 0, "params": 0, "has_types": False,
                        "kind": "class", "methods": n_methods,
                    })

coverage = documented / total_public * 100 if total_public > 0 else 0
print(f"Documentation audit: {total_public} public APIs")
print(f"  Documented: {documented} ({coverage:.1f}%)")
print(f"  Undocumented: {len(undocumented)}")
print(f"  Data in namespace: undocumented ({len(undocumented)} items)")
''',
    '''# undocumented persists from Turn 1
from collections import Counter

# Priority: large functions first, then classes, then small functions
def priority_score(item):
    score = item.get("loc", 0) * 2
    if item["kind"] == "class":
        score += item.get("methods", 0) * 10
    if item["params"] > 3:
        score += item["params"] * 5
    if not item["has_types"]:
        score += 10  # needs both docs and types
    return score

undocumented.sort(key=lambda x: -priority_score(x))

# Module-level coverage
module_gaps = Counter()
for item in undocumented:
    mod = item["file"].split("/")[0] if "/" in item["file"] else "(root)"
    module_gaps[mod] += 1

print(f"Documentation priorities ({len(undocumented)} items):")
print(f"  Worst modules: {module_gaps.most_common(5)}")
print()

print(f"Top 10 to document first:")
for item in undocumented[:10]:
    kind = item["kind"]
    extra = f"{item['params']} params" if kind == "function" else f"{item.get('methods', 0)} methods"
    types = "no types" if not item["has_types"] else "typed"
    print(f"  {item['file']}::{item['name']} ({kind}, {extra}, {types})")

print(f"\\nRecommendation: Start with {module_gaps.most_common(1)[0][0]} module ({module_gaps.most_common(1)[0][1]} gaps)")
''',
]

import os, time, json, sys, io

# Ensure symlink exists
src = "/workspace/ptc-mcp-benchmark/benchmark-workspace"
dst = "/workspace/benchmark-workspace"
if not os.path.exists(dst):
    os.symlink(src, dst)

SEEDS = [42, 123, 456, 789, 2024, 31415]
_batch_results = []

for _run_idx, _seed in enumerate(SEEDS):
    _ns = {"__builtins__": __builtins__}
    _old_stdout = sys.stdout
    sys.stdout = _captured = io.StringIO()

    _total_ms = 0
    _success = True
    _error_msg = ""

    for _turn_idx, _turn_code in enumerate(TURNS):
        _code = _turn_code.replace("{seed}", str(_seed))
        _start = time.perf_counter()
        try:
            exec(_code, _ns)
        except Exception as _e:
            _success = False
            _error_msg = f"Turn {_turn_idx}: {type(_e).__name__}: {_e}"
            _total_ms += (time.perf_counter() - _start) * 1000
            break
        _total_ms += (time.perf_counter() - _start) * 1000

    sys.stdout = _old_stdout
    _output = _captured.getvalue()

    _batch_results.append({
        "run": _run_idx,
        "seed": _seed,
        "wall_ms": round(_total_ms, 1),
        "success": _success,
        "error": _error_msg,
        "output_chars": len(_output),
        "output": _output[:4096],
        "tool_calls": len(TURNS),
    })
    _status = "OK" if _success else f"FAIL: {_error_msg[:80]}"
    print(f"Run {_run_idx} (seed={_seed}): {_total_ms:.0f}ms {_status} [{len(_output)} chars]")

# Write full results to file
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_H15.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


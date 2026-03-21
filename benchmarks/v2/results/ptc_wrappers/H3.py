TURNS = [
    '''import os, ast
from collections import defaultdict

# Scan codebase
files = []
imports = defaultdict(set)
entry_points = []

for root, dirs, fnames in os.walk("/workspace/benchmark-workspace"):
    dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ('__pycache__', 'venv', '.venv', 'node_modules')]
    for fname in fnames:
        if not fname.endswith('.py'):
            continue
        fpath = os.path.join(root, fname)
        rel = os.path.relpath(fpath, "/workspace/benchmark-workspace")
        try:
            source = open(fpath).read()
            tree = ast.parse(source)
            loc = len(source.splitlines())
        except Exception:
            continue

        files.append({"path": rel, "loc": loc})

        # Track imports
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                imports[rel].add(node.module.split('.')[0])

        # Detect entry points
        has_main = any(
            isinstance(n, ast.If) and isinstance(n.test, ast.Compare)
            and any(isinstance(c, ast.Constant) and c.value == "__main__" for c in [n.test.left] + n.test.comparators)
            for n in ast.walk(tree)
        )
        if has_main:
            entry_points.append(rel)

# Build module dependency graph
modules = defaultdict(list)
for f in files:
    parts = f["path"].split("/")
    if len(parts) > 1:
        modules[parts[0]].append(f)

print(f"Codebase scan: {len(files)} Python files, {sum(f['loc'] for f in files):,} LOC")
print(f"  Top-level modules: {len(modules)}")
print(f"  Entry points found: {len(entry_points)}")
print(f"  Data in namespace: files, imports, entry_points, modules")
''',
    '''# files, imports, entry_points, modules all persist from Turn 1
print(f"Entry points ({len(entry_points)}):")
for ep in sorted(entry_points):
    loc = next((f["loc"] for f in files if f["path"] == ep), 0)
    deps = imports.get(ep, set())
    print(f"  {ep} ({loc} LOC) — imports: {', '.join(sorted(deps)[:5])}")
''',
    '''# Analyze cross-module dependencies
from collections import Counter

coupling = Counter()
for fpath, deps in imports.items():
    src_module = fpath.split("/")[0] if "/" in fpath else "(root)"
    for dep in deps:
        if dep in modules and dep != src_module:
            coupling[(src_module, dep)] += 1

print(f"Module coupling (cross-module imports):")
for (src, dst), count in coupling.most_common(10):
    print(f"  {src} → {dst}: {count} imports")

# Identify most-depended-on modules
dep_counts = Counter()
for (_, dst), count in coupling.items():
    dep_counts[dst] += count
print(f"\\nMost depended-on modules:")
for mod, count in dep_counts.most_common(5):
    file_count = len(modules.get(mod, []))
    print(f"  {mod}: {count} incoming deps, {file_count} files")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_H3.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


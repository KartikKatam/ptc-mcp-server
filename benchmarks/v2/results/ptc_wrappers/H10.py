TURNS = [
    '''import ast, os
from collections import defaultdict

# Scan all imports in codebase
file_imports = {}
all_modules = set()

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

        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.add(alias.name.split('.')[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module.split('.')[0])

        file_imports[rel] = imports
        # Track internal modules
        parts = rel.split('/')
        if len(parts) > 1:
            all_modules.add(parts[0])

print(f"Dependency scan: {len(file_imports)} files, {len(all_modules)} internal modules")

# Categorize imports
stdlib = {'os', 'sys', 'json', 're', 'ast', 'pathlib', 'collections', 'typing',
           'dataclasses', 'enum', 'abc', 'io', 'time', 'datetime', 'math',
           'functools', 'itertools', 'hashlib', 'copy', 'logging', 'unittest',
           'subprocess', 'tempfile', 'contextlib', 'threading', 'argparse',
           'textwrap', 'shutil', 'uuid', 'random', 'struct', 'socket'}

all_imported = set()
for imps in file_imports.values():
    all_imported.update(imps)

third_party = all_imported - stdlib - all_modules - {'__future__', 'builtins'}
internal = all_imported & all_modules

print(f"  Stdlib: {len(all_imported & stdlib)} packages")
print(f"  Third-party: {len(third_party)} ({', '.join(sorted(third_party)[:10])})")
print(f"  Internal: {len(internal)} ({', '.join(sorted(internal))})")
print(f"  Data in namespace: file_imports, all_modules, stdlib, third_party")
''',
    '''# file_imports, all_modules persist from Turn 1
from collections import defaultdict

# Build directed graph of internal module dependencies
dep_graph = defaultdict(set)
for fpath, imports in file_imports.items():
    src_mod = fpath.split('/')[0] if '/' in fpath else None
    if not src_mod or src_mod not in all_modules:
        continue
    for imp in imports:
        if imp in all_modules and imp != src_mod:
            dep_graph[src_mod].add(imp)

# Detect circular dependencies (DFS)
def find_cycles(graph):
    cycles = []
    visited = set()
    path = []
    path_set = set()

    def dfs(node):
        if node in path_set:
            cycle_start = path.index(node)
            cycles.append(tuple(path[cycle_start:]))
            return
        if node in visited:
            return
        visited.add(node)
        path.append(node)
        path_set.add(node)
        for neighbor in graph.get(node, []):
            dfs(neighbor)
        path.pop()
        path_set.discard(node)

    for node in graph:
        dfs(node)
    return cycles

cycles = find_cycles(dep_graph)

# Find files that import modules not used in their code (heuristic)
potentially_unused = []
for fpath, imports in file_imports.items():
    try:
        source = open(os.path.join("/workspace/benchmark-workspace", fpath)).read()
        for imp in imports:
            # Simple heuristic: if the module name doesn't appear after the import section
            lines = source.splitlines()
            import_end = 0
            for i, l in enumerate(lines):
                if l.strip() and not l.strip().startswith(('import ', 'from ', '#', '"""', "\\'\\'\\'")):
                    import_end = i
                    break
            body = '\\n'.join(lines[import_end:])
            if imp not in body and imp not in {'os', 'sys', 'typing', '__future__'}:
                potentially_unused.append((fpath, imp))
    except Exception:
        continue

print(f"Dependency analysis:")
print(f"  Module dependency edges: {sum(len(v) for v in dep_graph.values())}")
print(f"  Circular dependencies: {len(cycles)}")
for cycle in cycles[:5]:
    print(f"    {' → '.join(cycle)} → {cycle[0]}")
print(f"  Potentially unused imports: {len(potentially_unused)}")
for fpath, imp in potentially_unused[:5]:
    print(f"    {fpath}: {imp}")
''',
    '''# dep_graph, cycles, potentially_unused persist from Turn 2
from collections import Counter

# Priority report
issues = []

# Circular deps are highest priority
for cycle in cycles:
    issues.append(("CIRCULAR_DEP", f"{' → '.join(cycle)}", "HIGH"))

# Most-imported modules (coupling hotspots)
import_counts = Counter()
for fpath, imports in file_imports.items():
    for imp in imports:
        if imp in all_modules:
            import_counts[imp] += 1

for mod, count in import_counts.most_common(3):
    if count > 20:
        issues.append(("COUPLING_HOTSPOT", f"{mod} imported by {count} files", "MEDIUM"))

# Unused imports (noise reduction)
for fpath, imp in potentially_unused[:10]:
    issues.append(("UNUSED_IMPORT", f"{fpath}: {imp}", "LOW"))

print(f"Dependency audit report ({len(issues)} issues):")
for severity in ["HIGH", "MEDIUM", "LOW"]:
    sev_issues = [i for i in issues if i[2] == severity]
    if sev_issues:
        print(f"\\n  [{severity}] ({len(sev_issues)} issues):")
        for kind, desc, _ in sev_issues[:5]:
            print(f"    {kind}: {desc}")

print(f"\\nTop coupled modules: {import_counts.most_common(5)}")
print(f"Recommendation: Resolve {len(cycles)} circular deps first, then reduce coupling")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_H10.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


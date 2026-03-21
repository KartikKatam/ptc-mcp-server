TASK_CODE = '''import os, ast, json
import networkx as nx

graph = nx.DiGraph()
module_files = {}

# Build module -> file mapping
for root, dirs, files in os.walk("/workspace/benchmark-workspace"):
    dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ('__pycache__', 'node_modules', '.git', '.venv', 'venv')]
    for fname in files:
        if not fname.endswith('.py'):
            continue
        fpath = os.path.join(root, fname)
        rel = os.path.relpath(fpath, "/workspace/benchmark-workspace")
        module = rel.replace('/', '.').replace('.py', '')
        if module.endswith('.__init__'):
            module = module[:-9]
        module_files[module] = rel
        graph.add_node(module)

# Parse imports
for module, rel_path in module_files.items():
    fpath = os.path.join("/workspace/benchmark-workspace", rel_path)
    try:
        tree = ast.parse(open(fpath).read())
    except (SyntaxError, UnicodeDecodeError):
        continue
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                target = alias.name.split('.')[0]
                if target in module_files or any(m.startswith(target + '.') for m in module_files):
                    graph.add_edge(module, alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module and node.level == 0:
                target = node.module.split('.')[0]
                if target in module_files or any(m.startswith(target + '.') for m in module_files):
                    graph.add_edge(module, node.module)

# Analysis
cycles = list(nx.simple_cycles(graph))
pagerank = nx.pagerank(graph) if len(graph) > 0 else {}
top_central = sorted(pagerank.items(), key=lambda x: -x[1])[:15]

print(f"Import Dependency Graph Analysis")
print(f"  Modules: {graph.number_of_nodes()} | Edges: {graph.number_of_edges()}")
print(f"  Circular dependencies: {len(cycles)}")
print()

if cycles:
    print("  Circular dependencies (showing first 5):")
    for i, cycle in enumerate(cycles[:5]):
        print(f"    {i+1}. {' -> '.join(cycle[:6])}{'...' if len(cycle) > 6 else ''} -> {cycle[0]}")
    print()

print("  Top 15 most central modules (PageRank):")
for i, (mod, score) in enumerate(top_central, 1):
    print(f"    {i:>2}. {score:.4f} — {mod}")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_A5.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


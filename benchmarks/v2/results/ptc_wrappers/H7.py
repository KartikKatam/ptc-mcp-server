TURNS = [
    '''import ast, os

# Generate a synthetic stack trace from the actual codebase
files_with_funcs = []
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
            if isinstance(node, ast.FunctionDef) and len(node.body) > 5:
                files_with_funcs.append((rel, node.name, node.lineno, getattr(node, 'end_lineno', node.lineno + 10)))

# Build a synthetic call chain from real functions
import random
random.seed({seed})
chain = random.sample(files_with_funcs, min(5, len(files_with_funcs)))

# The "error" is in the last function of the chain
error_file, error_func, error_line, _ = chain[-1]
stack_frames = []
for f, func, line, _ in chain:
    stack_frames.append({"file": f, "function": func, "line": line})

print(f"Stack trace analysis: {len(stack_frames)} frames")
for i, frame in enumerate(stack_frames):
    marker = " ← ERROR" if i == len(stack_frames) - 1 else ""
    print(f"  Frame {i}: {frame['file']}:{frame['line']} in {frame['function']}(){marker}")
print(f"Error location identified: {error_file}::{error_func} line {error_line}")
''',
    '''# chain, error_file, error_func persist from Turn 1
error_path = os.path.join("/workspace/benchmark-workspace", error_file)
source = open(error_path).read()
lines = source.splitlines()

# Get the error function's code
tree = ast.parse(source)
for node in ast.walk(tree):
    if isinstance(node, ast.FunctionDef) and node.name == error_func:
        start = node.lineno - 1
        end = getattr(node, 'end_lineno', start + 20)
        func_lines = lines[start:end]
        # Analyze: count complexity indicators
        n_branches = sum(1 for l in func_lines if any(kw in l for kw in ['if ', 'elif ', 'except ', 'for ', 'while ']))
        n_calls = sum(1 for n2 in ast.walk(node) if isinstance(n2, ast.Call))
        has_try = any('try:' in l for l in func_lines)
        break
else:
    func_lines = ["<not found>"]
    n_branches, n_calls, has_try = 0, 0, False

print(f"Bug analysis: {error_func}() in {error_file}")
print(f"  Length: {len(func_lines)} lines, {n_branches} branches, {n_calls} calls")
print(f"  Has error handling: {has_try}")
print(f"  Complexity: {'HIGH' if n_branches > 5 else 'MEDIUM' if n_branches > 2 else 'LOW'}")
''',
    '''# chain persists — analyze the full call chain
import collections

caller_analysis = []
for f, func, line, end_line in chain:
    fpath = os.path.join("/workspace/benchmark-workspace", f)
    try:
        source = open(fpath).read()
        tree = ast.parse(source)
    except Exception:
        continue

    # Count how many other functions in the file call this function
    callers = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name != func:
            for subnode in ast.walk(node):
                if isinstance(subnode, ast.Call):
                    call_name = ""
                    if isinstance(subnode.func, ast.Name):
                        call_name = subnode.func.id
                    elif isinstance(subnode.func, ast.Attribute):
                        call_name = subnode.func.attr
                    if call_name == func:
                        callers.append(node.name)
    caller_analysis.append({"file": f, "func": func, "callers": callers})

print(f"Root cause analysis:")
print(f"  Call chain depth: {len(chain)} frames")
for ca in caller_analysis:
    n_callers = len(ca["callers"])
    impact = "HIGH" if n_callers > 3 else "MEDIUM" if n_callers > 0 else "LOW"
    print(f"  {ca['file']}::{ca['func']}() — {n_callers} callers, impact={impact}")

# Root cause determination
root = caller_analysis[0]
error = caller_analysis[-1]
print(f"\\nRoot cause: {root['file']}::{root['func']}() triggers chain to {error['file']}::{error['func']}()")
print(f"Recommendation: Fix {error['func']}(), add error handling in {root['func']}()")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_H7.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


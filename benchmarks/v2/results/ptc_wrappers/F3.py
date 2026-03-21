TASK_CODE = '''import subprocess, tempfile, os

# Messy Python code to format
messy_code = \'\'\'
import   os,sys
from  collections import   OrderedDict,defaultdict
import json
def   calculate_stuff(  x,y ,z):
    result=x+y    *z
    if  result>100:
        print(  "big number: "+str(result))
        return    result
    elif result<0:
        print("negative")
        return abs(  result)
    else :
        return result

class  MyClass :
    def __init__(self,  name,  value=None):
        self.name=name
        self.value=value if value   else   "default"
    def   process(self ):
        data=[1,2,3,4,5]
        filtered=  [x for x in data  if  x>2]
        return {"name":self.name,"data":filtered,"value":self.value}
\'\'\'

# Write to temp file
tmp = tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False)
tmp.write(messy_code)
tmp.close()

# Format with ruff
fmt_result = subprocess.run(
    ["ruff", "format", tmp.name],
    capture_output=True, text=True, timeout=10,
)

# Lint with ruff
lint_result = subprocess.run(
    ["ruff", "check", tmp.name, "--output-format", "text"],
    capture_output=True, text=True, timeout=10,
)

# Read formatted code
with open(tmp.name) as f:
    formatted = f.read()

os.unlink(tmp.name)

print("Code Formatting & Linting")
print(f"  Input: {len(messy_code)} chars")
print(f"  Output: {len(formatted)} chars")
print()

if lint_result.stdout.strip():
    issues = lint_result.stdout.strip().split("\\n")
    print(f"  Lint issues ({len(issues)}):")
    for issue in issues[:10]:
        # Clean up temp file path
        cleaned = issue.split("/")[-1] if "/" in issue else issue
        print(f"    {cleaned}")
else:
    print("  Lint: clean")

print()
print("  Formatted code:")
print(formatted)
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_F3.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


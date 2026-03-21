TASK_CODE = '''from hypothesis import given, settings, assume, HealthCheck
from hypothesis import strategies as st
import json

# Define the function under test
def merge_configs(base: dict, override: dict) -> dict:
    """Deep merge two config dicts. Override takes precedence."""
    result = base.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = merge_configs(result[key], value)
        else:
            result[key] = value
    return result

# Define properties
json_values = st.recursive(
    st.none() | st.booleans() | st.integers(-1000, 1000) | st.text(max_size=20),
    lambda children: st.lists(children, max_size=5) | st.dictionaries(
        st.text(min_size=1, max_size=10), children, max_size=5
    ),
    max_leaves=20,
)

json_dicts = st.dictionaries(st.text(min_size=1, max_size=10), json_values, max_size=10)

violations = []
total_tests = 0

# Property 1: Override keys appear in result
@given(base=json_dicts, override=json_dicts)
@settings(max_examples=50, suppress_health_check=[HealthCheck.too_slow])
def test_override_present(base, override):
    global total_tests
    total_tests += 1
    result = merge_configs(base, override)
    for key in override:
        if key not in result:
            violations.append(f"Override key '{key}' missing from result")

# Property 2: Base-only keys preserved
@given(base=json_dicts, override=json_dicts)
@settings(max_examples=50, suppress_health_check=[HealthCheck.too_slow])
def test_base_preserved(base, override):
    global total_tests
    total_tests += 1
    result = merge_configs(base, override)
    for key in base:
        if key not in override and key not in result:
            violations.append(f"Base key '{key}' lost during merge")

# Property 3: Empty override = identity
@given(base=json_dicts)
@settings(max_examples=50, suppress_health_check=[HealthCheck.too_slow])
def test_identity(base):
    global total_tests
    total_tests += 1
    result = merge_configs(base, {})
    if result != base:
        violations.append(f"merge(base, {{}}) != base")

# Property 4: Result is JSON-serializable
@given(base=json_dicts, override=json_dicts)
@settings(max_examples=50, suppress_health_check=[HealthCheck.too_slow])
def test_serializable(base, override):
    global total_tests
    total_tests += 1
    result = merge_configs(base, override)
    try:
        json.dumps(result)
    except (TypeError, ValueError) as e:
        violations.append(f"Result not JSON-serializable: {e}")

# Run all tests
for test_fn in [test_override_present, test_base_preserved, test_identity, test_serializable]:
    try:
        test_fn()
    except Exception as e:
        violations.append(f"{test_fn.__name__}: {e}")

print(f"Property-Based Testing: merge_configs()")
print(f"  Total tests run: ~{total_tests}")
print(f"  Properties tested: 4")
print(f"  Violations found: {len(violations)}")
if violations:
    for v in violations[:10]:
        print(f"    - {v}")
else:
    print(f"  All properties held — function appears correct")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_F2.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


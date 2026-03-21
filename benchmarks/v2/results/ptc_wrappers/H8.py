TURNS = [
    '''import random, hashlib
from collections import Counter, defaultdict

SEED = {seed}
random.seed(SEED)

# Generate 200 test results across 5 runs (simulating CI history)
test_names = [f"test_{module}_{func}" for module in
    ["auth", "api", "db", "cache", "queue", "storage", "logging", "config"]
    for func in ["create", "read", "update", "delete", "list", "validate",
                 "timeout", "retry", "batch", "stream", "connect", "close",
                 "init", "cleanup", "transform", "serialize", "compress",
                 "encrypt", "decode", "normalize", "filter", "aggregate",
                 "subscribe", "publish", "ack"]][:200]

N_RUNS = 5
test_results = {}
for name in test_names:
    # Deterministic behavior per test
    h = int(hashlib.md5(f"{name}{SEED}".encode()).hexdigest()[:8], 16)
    if h % 100 < 5:       # 5% always fail
        test_results[name] = [False] * N_RUNS
    elif h % 100 < 12:    # 7% flaky
        test_results[name] = [random.random() > 0.4 for _ in range(N_RUNS)]
    else:                  # 88% always pass
        test_results[name] = [True] * N_RUNS

total = len(test_results)
all_pass = sum(1 for r in test_results.values() if all(r))
all_fail = sum(1 for r in test_results.values() if not any(r))
flaky = total - all_pass - all_fail

print(f"Test suite: {total} tests, {N_RUNS} runs each")
print(f"  Always pass: {all_pass} ({all_pass/total*100:.0f}%)")
print(f"  Always fail: {all_fail} ({all_fail/total*100:.0f}%)")
print(f"  Flaky: {flaky} ({flaky/total*100:.0f}%)")
print(f"  Data in namespace: test_results ({total} tests)")
''',
    '''# test_results persists from Turn 1
from collections import Counter

# Categorize failures with module-level analysis
module_failures = Counter()
categories = {"real_failures": [], "flaky_tests": []}
for name, runs in test_results.items():
    if all(runs):
        continue
    module = name.split("_")[1]
    fail_rate = sum(1 for r in runs if not r) / len(runs)
    if not any(runs):  # always fails
        categories["real_failures"].append((name, module, fail_rate))
        module_failures[module] += 1
    else:
        categories["flaky_tests"].append((name, module, fail_rate))

print(f"Failure categorization:")
print(f"  Real failures: {len(categories['real_failures'])}")
for name, module, rate in sorted(categories["real_failures"], key=lambda x: -x[2]):
    print(f"    {name} (100% fail rate)")
print(f"  Flaky tests: {len(categories['flaky_tests'])}")
for name, module, rate in sorted(categories["flaky_tests"], key=lambda x: -x[2])[:5]:
    print(f"    {name} ({rate:.0%} fail rate)")
print(f"  Modules with most failures: {module_failures.most_common(3)}")
''',
    '''# categories, test_results persist from Turns 1-2
from collections import Counter

# Priority fix list: real failures first, then high-fail-rate flaky
fix_priority = []
for name, module, rate in categories["real_failures"]:
    fix_priority.append((name, module, rate, "MUST_FIX", "investigate root cause"))
for name, module, rate in sorted(categories["flaky_tests"], key=lambda x: -x[2]):
    action = "add retry logic" if rate < 0.5 else "investigate timing/resource issue"
    fix_priority.append((name, module, rate, "FLAKY", action))

module_counts = Counter(m for _, m, _, _, _ in fix_priority)
print(f"Fix priority ({len(fix_priority)} issues):")
print(f"  By module: {dict(module_counts.most_common(5))}")
print()
for name, module, rate, severity, action in fix_priority[:8]:
    print(f"  [{severity}] {name}: {rate:.0%} fail → {action}")
if len(fix_priority) > 8:
    print(f"  ... and {len(fix_priority) - 8} more")
print(f"\\nRecommendation: Start with {module_counts.most_common(1)[0][0]} module ({module_counts.most_common(1)[0][1]} failures)")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_H8.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


TASK_CODE = '''import json, random, hashlib
from collections import Counter

SEED = {seed}
random.seed(SEED)

# Generate 5000 structured error entries
error_types = ["ConnectionTimeout", "AuthenticationFailed", "RateLimitExceeded",
               "InvalidPayload", "DatabaseDeadlock", "MemoryExhausted",
               "FileNotFound", "PermissionDenied", "CertificateExpired"]
services = ["api-gateway", "auth-service", "worker-pool", "db-proxy", "storage"]
severities = ["CRITICAL", "ERROR", "WARNING"]

errors = []
for i in range(5000):
    etype = random.choices(error_types, weights=[30,10,25,15,5,3,5,4,3])[0]
    errors.append({
        "ts": f"2024-01-{random.randint(1,28):02d}T{random.randint(0,23):02d}:{random.randint(0,59):02d}",
        "type": etype,
        "service": random.choice(services),
        "severity": random.choices(severities, weights=[5,60,35])[0],
        "trace_hash": hashlib.md5(f"{etype}{i%20}".encode()).hexdigest()[:8],
    })

# Compact summary — what agent needs to prioritize
counts = Counter(e["type"] for e in errors)
sev_counts = Counter(e["severity"] for e in errors)
svc_counts = Counter((e["service"], e["type"]) for e in errors)

print(f"Error triage: {len(errors)} entries")
print(f"  Severity: {dict(sev_counts)}")
print(f"  Top error types:")
for etype, count in counts.most_common(5):
    pct = count / len(errors) * 100
    svcs = [s for (s, t), c in svc_counts.items() if t == etype]
    print(f"    {etype}: {count} ({pct:.1f}%) — services: {set(svcs)}")
print(f"  Unique traces: {len(set(e['trace_hash'] for e in errors))}")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_H2.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


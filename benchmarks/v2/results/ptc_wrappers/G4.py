TASK_CODE = '''import asyncio
import json
import os
import tempfile
import fcntl

TEST_FILE = "/tmp/ptc_concurrent_test.json"
N_WRITERS = 4
N_WRITES_EACH = 50

async def writer(writer_id: int, use_locking: bool) -> dict:
    successes = 0
    failures = 0
    for i in range(N_WRITES_EACH):
        try:
            data = {"writer": writer_id, "seq": i, "value": f"w{writer_id}_s{i}"}
            if use_locking:
                fd = os.open(TEST_FILE, os.O_RDWR | os.O_CREAT)
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX)
                    # Read current
                    os.lseek(fd, 0, os.SEEK_SET)
                    content = os.read(fd, 1_000_000).decode() or "[]"
                    entries = json.loads(content)
                    entries.append(data)
                    # Write back
                    new_content = json.dumps(entries).encode()
                    os.ftruncate(fd, 0)
                    os.lseek(fd, 0, os.SEEK_SET)
                    os.write(fd, new_content)
                    successes += 1
                finally:
                    fcntl.flock(fd, fcntl.LOCK_UN)
                    os.close(fd)
            else:
                # No locking — demonstrate corruption
                with open(TEST_FILE, "r") as f:
                    entries = json.loads(f.read() or "[]")
                entries.append(data)
                with open(TEST_FILE, "w") as f:
                    json.dump(entries, f)
                successes += 1
            await asyncio.sleep(0)  # Yield to other writers
        except Exception as e:
            failures += 1
    return {"writer_id": writer_id, "successes": successes, "failures": failures}

async def run_test(use_locking: bool) -> dict:
    # Initialize file
    with open(TEST_FILE, "w") as f:
        json.dump([], f)

    tasks = [writer(i, use_locking) for i in range(N_WRITERS)]
    results = await asyncio.gather(*tasks)

    # Verify data integrity
    with open(TEST_FILE) as f:
        final_data = json.loads(f.read())

    expected = N_WRITERS * N_WRITES_EACH
    actual = len(final_data)
    # Check for duplicates or missing entries
    seen = set()
    duplicates = 0
    for entry in final_data:
        key = (entry["writer"], entry["seq"])
        if key in seen:
            duplicates += 1
        seen.add(key)

    return {
        "locking": use_locking,
        "expected_entries": expected,
        "actual_entries": actual,
        "missing": expected - actual,
        "duplicates": duplicates,
        "writer_results": results,
    }

# Run both variants
print("Concurrent File Access Test")
print(f"  {N_WRITERS} writers x {N_WRITES_EACH} writes = {N_WRITERS * N_WRITES_EACH} expected entries")
print()

loop = asyncio.get_event_loop()

# Without locking
result_no_lock = loop.run_until_complete(run_test(use_locking=False))
print(f"  WITHOUT locking:")
print(f"    Entries: {result_no_lock['actual_entries']}/{result_no_lock['expected_entries']}")
print(f"    Missing: {result_no_lock['missing']} | Duplicates: {result_no_lock['duplicates']}")
integrity = "INTACT" if result_no_lock['missing'] == 0 and result_no_lock['duplicates'] == 0 else "CORRUPTED"
print(f"    Data integrity: {integrity}")
print()

# With locking
result_locked = loop.run_until_complete(run_test(use_locking=True))
print(f"  WITH fcntl.flock:")
print(f"    Entries: {result_locked['actual_entries']}/{result_locked['expected_entries']}")
print(f"    Missing: {result_locked['missing']} | Duplicates: {result_locked['duplicates']}")
integrity = "INTACT" if result_locked['missing'] == 0 and result_locked['duplicates'] == 0 else "CORRUPTED"
print(f"    Data integrity: {integrity}")

# Cleanup
os.unlink(TEST_FILE)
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_G4.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


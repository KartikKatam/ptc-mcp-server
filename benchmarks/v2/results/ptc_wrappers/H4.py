TURNS = [
    '''def parse_plate_text(raw: str) -> dict:
    """Parse license plate OCR output into structured data.
    Bug: doesn't handle plates with spaces or special formats."""
    parts = raw.strip().split("-")
    return {
        "state": parts[0],
        "number": parts[1],
        "type": parts[2] if len(parts) > 2 else "standard",
    }

# Test cases
tests = [
    ("CA-1234", {"state": "CA", "number": "1234", "type": "standard"}),
    ("NY-ABC-1234", {"state": "NY", "number": "ABC", "type": "1234"}),
    ("TX-5678-TEMP", {"state": "TX", "number": "5678", "type": "TEMP"}),
    ("CA 1234", {"state": "CA", "number": "1234", "type": "standard"}),  # space separator
    ("123-ABC", {"state": "123", "number": "ABC", "type": "standard"}),  # numeric state
]

passed = 0
failed = 0
for raw, expected in tests:
    try:
        result = parse_plate_text(raw)
        if result == expected:
            passed += 1
        else:
            failed += 1
            print(f"  FAIL: parse_plate_text({raw!r}) = {result}, expected {expected}")
    except Exception as e:
        failed += 1
        print(f"  ERROR: parse_plate_text({raw!r}) raised {type(e).__name__}: {e}")

print(f"Turn 1 — Initial tests: {passed} passed, {failed} failed")
''',
    '''def parse_plate_text(raw: str) -> dict:
    """Fixed: handle both dash and space separators."""
    text = raw.strip()
    # Normalize separator
    if "-" in text:
        parts = text.split("-")
    else:
        parts = text.split()

    return {
        "state": parts[0] if parts else "",
        "number": parts[1] if len(parts) > 1 else "",
        "type": parts[2] if len(parts) > 2 else "standard",
    }

# Re-run same tests
passed = 0
failed = 0
for raw, expected in tests:  # tests persists from Turn 1
    try:
        result = parse_plate_text(raw)
        if result == expected:
            passed += 1
        else:
            failed += 1
            print(f"  FAIL: parse_plate_text({raw!r}) = {result}, expected {expected}")
    except Exception as e:
        failed += 1
        print(f"  ERROR: parse_plate_text({raw!r}) raised {type(e).__name__}: {e}")

print(f"Turn 2 — After fix: {passed} passed, {failed} failed")
''',
    '''# parse_plate_text persists from Turn 2
edge_cases = [
    ("", {"state": "", "number": "", "type": "standard"}),
    ("CA", {"state": "CA", "number": "", "type": "standard"}),
    ("  CA-1234  ", {"state": "CA", "number": "1234", "type": "standard"}),
    ("CA-1234-TEMP-EXTRA", {"state": "CA", "number": "1234", "type": "TEMP"}),
    ("Ö-1234", {"state": "Ö", "number": "1234", "type": "standard"}),
]

passed = 0
failed = 0
for raw, expected in edge_cases:
    try:
        result = parse_plate_text(raw)
        if result == expected:
            passed += 1
        else:
            failed += 1
            print(f"  FAIL: parse_plate_text({raw!r}) = {result}, expected {expected}")
    except Exception as e:
        failed += 1
        print(f"  ERROR: parse_plate_text({raw!r}) raised {type(e).__name__}: {e}")

print(f"Turn 3 — Edge cases: {passed} passed, {failed} failed")
all_pass = passed == len(edge_cases) and all(
    parse_plate_text(r) == e for r, e in tests
)
print(f"Overall: {'ALL PASS' if all_pass else 'FAILURES REMAIN'}")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_H4.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


TURNS = [
    '''import random, hashlib

SEED = {seed}
random.seed(SEED)

# Generate synthetic diff with deliberate issues
diff_files = []
issue_types = ["bug", "style", "security", "performance", "logic"]

for i in range(15):
    fname = f"src/module_{chr(97 + i % 8)}/handler_{i}.py"
    n_additions = random.randint(5, 40)
    n_deletions = random.randint(2, 20)

    # Inject issues into additions
    issues = []
    h = int(hashlib.md5(f"{fname}{SEED}".encode()).hexdigest()[:8], 16)
    if h % 5 == 0:
        issues.append(("bug", "missing null check before attribute access", random.randint(10, 50)))
    if h % 4 == 0:
        issues.append(("security", "user input passed to eval() without sanitization", random.randint(15, 45)))
    if h % 3 == 0:
        issues.append(("style", "function exceeds 50 lines", random.randint(1, 30)))
    if h % 7 == 0:
        issues.append(("performance", "N+1 query pattern in loop", random.randint(20, 40)))
    if h % 6 == 0:
        issues.append(("logic", "off-by-one in range boundary", random.randint(5, 35)))

    diff_files.append({
        "file": fname,
        "additions": n_additions,
        "deletions": n_deletions,
        "issues": issues,
    })

total_additions = sum(f["additions"] for f in diff_files)
total_deletions = sum(f["deletions"] for f in diff_files)
total_issues = sum(len(f["issues"]) for f in diff_files)

print(f"Diff analysis: {len(diff_files)} files changed")
print(f"  +{total_additions} -{total_deletions} lines")
print(f"  Potential issues found: {total_issues}")
print(f"  Data in namespace: diff_files")
''',
    '''# diff_files persists from Turn 1
from collections import Counter

# Categorize issues by severity
severity_map = {"security": "CRITICAL", "bug": "HIGH", "logic": "HIGH",
                "performance": "MEDIUM", "style": "LOW"}
all_issues = []
for f in diff_files:
    for issue_type, desc, line in f["issues"]:
        all_issues.append({
            "file": f["file"], "type": issue_type,
            "severity": severity_map[issue_type],
            "description": desc, "line": line,
        })

by_severity = Counter(i["severity"] for i in all_issues)
by_type = Counter(i["type"] for i in all_issues)

print(f"Issue analysis ({len(all_issues)} issues):")
print(f"  By severity: {dict(by_severity)}")
print(f"  By type: {dict(by_type)}")
print()
for sev in ["CRITICAL", "HIGH", "MEDIUM", "LOW"]:
    sev_issues = [i for i in all_issues if i["severity"] == sev]
    if sev_issues:
        print(f"  [{sev}]:")
        for i in sev_issues:
            print(f"    {i['file']}:{i['line']} — {i['type']}: {i['description']}")
''',
    '''# all_issues, diff_files persist from Turns 1-2
# Prioritized review summary
blocking = [i for i in all_issues if i["severity"] in ("CRITICAL", "HIGH")]
non_blocking = [i for i in all_issues if i["severity"] in ("MEDIUM", "LOW")]

print(f"Code Review Summary:")
print(f"  Verdict: {'BLOCK — must fix {len(blocking)} critical/high issues' if blocking else 'APPROVE with {len(non_blocking)} suggestions'}")
print(f"  Blocking issues: {len(blocking)}")
print(f"  Suggestions: {len(non_blocking)}")
print()
if blocking:
    print(f"Must fix before merge:")
    for i in blocking:
        print(f"  {i['file']}:{i['line']} [{i['type']}] {i['description']}")
print()
files_needing_review = set(i["file"] for i in blocking)
clean_files = [f["file"] for f in diff_files if f["file"] not in files_needing_review]
print(f"Clean files ({len(clean_files)}): {', '.join(f.split('/')[-1] for f in clean_files[:5])}")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_H13.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


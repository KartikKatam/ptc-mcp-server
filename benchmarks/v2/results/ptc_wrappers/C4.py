TASK_CODE = '''import os, json, glob

# Find first two JSON schema files
schema_files = []
for root, dirs, files in os.walk("/workspace/benchmark-workspace"):
    dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ('__pycache__', 'node_modules', '.git')]
    for f in sorted(files):
        if f.endswith('.schema.json') or (f.endswith('.json') and 'schema' in f.lower()):
            schema_files.append(os.path.join(root, f))
        if len(schema_files) >= 2:
            break
    if len(schema_files) >= 2:
        break

if len(schema_files) < 2:
    # Fallback: use any two JSON files
    for root, dirs, files in os.walk("/workspace/benchmark-workspace"):
        dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ('__pycache__', 'node_modules', '.git')]
        for f in sorted(files):
            if f.endswith('.json') and os.path.join(root, f) not in schema_files:
                schema_files.append(os.path.join(root, f))
            if len(schema_files) >= 2:
                break
        if len(schema_files) >= 2:
            break

if len(schema_files) < 2:
    print("ERROR: Could not find 2 JSON files to compare")
else:
    from deepdiff import DeepDiff

    with open(schema_files[0]) as f1, open(schema_files[1]) as f2:
        data1 = json.load(f1)
        data2 = json.load(f2)

    rel1 = os.path.relpath(schema_files[0], "/workspace/benchmark-workspace")
    rel2 = os.path.relpath(schema_files[1], "/workspace/benchmark-workspace")

    diff = DeepDiff(data1, data2, ignore_order=True, verbose_level=2)

    print(f"Structural Diff: {rel1} vs {rel2}")
    print()

    categories = [
        ("dictionary_item_added", "Added keys"),
        ("dictionary_item_removed", "Removed keys"),
        ("values_changed", "Changed values"),
        ("type_changes", "Type changes"),
        ("iterable_item_added", "Added items"),
        ("iterable_item_removed", "Removed items"),
    ]

    total_changes = 0
    for key, label in categories:
        items = diff.get(key, {})
        if items:
            count = len(items) if isinstance(items, dict) else len(items)
            total_changes += count
            print(f"  {label} ({count}):")
            shown = list(items.items())[:5] if isinstance(items, dict) else list(items)[:5]
            for item in shown:
                if isinstance(item, tuple):
                    path, detail = item
                    if isinstance(detail, dict) and 'new_value' in detail:
                        print(f"    {path}: {detail.get('old_value', '?')} -> {detail['new_value']}")
                    else:
                        print(f"    {path}: {detail}")
                else:
                    print(f"    {item}")
            if len(items) > 5:
                print(f"    ... and {len(items) - 5} more")
            print()

    if total_changes == 0:
        print("  No structural differences found (files are identical)")
    else:
        print(f"  Total changes: {total_changes}")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_C4.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


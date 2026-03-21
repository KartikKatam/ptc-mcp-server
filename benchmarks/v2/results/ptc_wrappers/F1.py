TASK_CODE = '''import os, json, glob

# Find first JSON schema file
schema_path = None
for root, dirs, files in os.walk("/workspace/benchmark-workspace"):
    dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ('__pycache__', 'node_modules', '.git')]
    for f in sorted(files):
        if f.endswith('.schema.json'):
            schema_path = os.path.join(root, f)
            break
    if schema_path:
        break

if not schema_path:
    print("ERROR: No .schema.json files found in workspace")
else:
    with open(schema_path) as f:
        schema = json.load(f)

    rel_path = os.path.relpath(schema_path, "/workspace/benchmark-workspace")
    print(f"Schema: {rel_path}")
    print(f"  Title: {schema.get('title', 'N/A')}")
    print(f"  Properties: {len(schema.get('properties', {}))}")
    print()

    # Generate Pydantic model from schema
    props = schema.get("properties", {})
    required = set(schema.get("required", []))

    type_map = {
        "string": "str",
        "integer": "int",
        "number": "float",
        "boolean": "bool",
        "array": "list",
        "object": "dict",
    }

    lines = [
        "from pydantic import BaseModel, Field",
        "from typing import Optional, Any",
        "",
        f"class {schema.get('title', 'GeneratedModel').replace(' ', '')}(BaseModel):",
        "    model_config = {'extra': 'forbid'}",
        "",
    ]

    for prop_name, prop_def in props.items():
        prop_type = type_map.get(prop_def.get("type", "string"), "Any")
        desc = prop_def.get("description", "").replace("'", "\\\\'").replace('"', '\\\\"')
        if prop_name in required:
            if desc:
                lines.append(f"    {prop_name}: {prop_type} = Field(description='{desc[:60]}')")
            else:
                lines.append(f"    {prop_name}: {prop_type}")
        else:
            if desc:
                lines.append(f"    {prop_name}: Optional[{prop_type}] = Field(None, description='{desc[:60]}')")
            else:
                lines.append(f"    {prop_name}: Optional[{prop_type}] = None")

    model_code = "\\n".join(lines)
    print("Generated Pydantic model:")
    print(model_code)
    print()

    # Execute the generated model to verify it compiles
    try:
        exec(model_code)
        model_class = locals()[schema.get('title', 'GeneratedModel').replace(' ', '')]

        # Create a test instance with required fields
        test_data = {}
        for prop_name in required:
            prop_def = props[prop_name]
            ptype = prop_def.get("type", "string")
            if ptype == "string":
                test_data[prop_name] = "test"
            elif ptype == "integer":
                test_data[prop_name] = 1
            elif ptype == "number":
                test_data[prop_name] = 1.0
            elif ptype == "boolean":
                test_data[prop_name] = True
            elif ptype == "array":
                test_data[prop_name] = []
            elif ptype == "object":
                test_data[prop_name] = {}

        instance = model_class(**test_data)
        print(f"Validation: PASS")
        print(f"  Test instance: {instance.model_dump()}")
    except Exception as e:
        print(f"Validation: FAIL — {e}")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_F1.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")


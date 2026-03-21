---
name: ptc-sandbox
description: Execute Python code in persistent sandboxed containers with direct filesystem, network, and shell access
triggers:
  - agent needs to analyze multiple files
  - agent needs to process data and return summaries
  - agent needs to run computations in isolation
loads_role_spec: true
---

# PTC Sandbox

## ptc_execute API

```
ptc_execute(agent_id: str, role: str, code: str, timeout: int = 0) -> str
```

- `code`: Python code to execute. Top-level `await` is supported.
- Returns: JSON with `stdout`, `stderr`, `return_code`, `namespace_keys`.
- Only `print()` output enters your context window. Everything else stays in the container.
- This is the 88.5% token reduction: process data in the container, print only what you need.

## Direct Python (No Internal Tools)

PTC V2 containers have bridge networking and read-write `/workspace` mount. Write plain Python — no `await tool()` pattern.

### Files: open() directly

```python
# Read
with open("/workspace/src/main.py") as f:
    content = f.read()

# Write
with open("/workspace/output.json", "w") as f:
    json.dump(results, f)

# Walk directory tree
import os
for root, dirs, files in os.walk("/workspace/src"):
    for f in files:
        if f.endswith(".py"):
            path = os.path.join(root, f)
            with open(path) as fh:
                code = fh.read()
```

### HTTP: requests library

```python
import requests
resp = requests.get("https://api.example.com/data")
data = resp.json()
print(json.dumps({"status": resp.status_code, "items": len(data)}))
```

### Shell: subprocess

```python
import subprocess
result = subprocess.run(
    ["git", "log", "--oneline", "-20"],
    capture_output=True, text=True, cwd="/workspace"
)
print(result.stdout)
```

### Analysis: installed packages

```python
import ast, networkx as nx, json

# Parse and analyze — packages are pre-installed per role
tree = ast.parse(code)
classes = [n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
print(json.dumps({"classes": classes}))
```

## Execution Strategy: Bulk vs Interleaved

**Bulk mode** (default for simple tasks): Batch all operations into one ptc_execute call with loops. Use when the task is straightforward aggregation — count files, list symbols, compute metrics.

**Interleaved mode** (for multi-step analysis): Make separate PTC calls per reasoning step. One analytical step = one ptc_execute call. Use when:
- The task requires tracing data across multiple files (config → usage → constraints)
- The task has 3+ logical steps that build on each other
- You need to decide what to investigate next based on intermediate results
- The task description mentions "trace", "follow", "propagate", "chain"

In interleaved mode, each PTC call should:
1. Perform ONE analytical step
2. Print structured results (see Print Discipline below)
3. Let you reason about what to do next before the next call

Example — Config Parameter Trace:
- Call 1: Parse config files, extract all parameter definitions → print param names and types
- [Think: which params are used across modules? What should I trace?]
- Call 2: Search for usages of each param across the codebase → print usage sites
- [Think: what constraints emerge from how these params are used?]
- Call 3: Synthesize constraints from usage patterns → print final analysis

## Between-Call Reasoning

After each ptc_execute call, before making the next one, reason in natural language:
1. **What did I learn?** — Summarize key findings from the PTC output
2. **What's still unknown?** — Identify gaps in your analysis
3. **What should the next call investigate?** — Plan the specific next step
4. **Am I done?** — Could I answer the task now, or do I need more data?

This reasoning happens in your natural language output, NOT inside Python code. The PTC container handles computation; you handle judgment and direction.

Do NOT skip this reasoning step. Even if you think you know what to do next, articulating it helps catch gaps and wrong assumptions.

## Print Discipline — Structured for Reasoning

When printing PTC results, structure them for YOUR next reasoning step, not just for token savings:

```python
# GOOD: Structured for self-reasoning
print(json.dumps({
    "step": "config_extraction",
    "found": len(params),
    "key_findings": [p["name"] for p in params[:10]],
    "open_questions": [
        f"param '{p['name']}' has no type annotation" for p in untyped
    ],
    "next_step_hint": f"{len(usage_sites)} usage sites to trace"
}, indent=2))

# BAD: Just counts (token-efficient but reasoning-poor)
print(json.dumps({"count": len(params)}))

# BAD: Raw dump (token-wasteful)
print(json.dumps(params))
```

Include in every PTC output:
- `key_findings`: The 3-5 most important things learned
- `open_questions`: What you still don't know
- `counts`: Numeric summaries for verification
- `next_step_hint`: What should come next (if more analysis needed)

## State Persistence — Incremental Analysis

Variables from previous `ptc_execute` calls survive in the same namespace. USE THIS STRATEGICALLY:

**Build state incrementally across calls:**
- Call 1: Load and parse files → variables `trees`, `file_data` persist
- Call 2: Query the already-parsed ASTs → variable `results` persists
- Call 3: Cross-reference results with new data → final synthesis

**Rules for namespace-aware analysis:**
1. NEVER re-read a file you already loaded. Reference the variable by name.
2. NEVER re-parse an AST you already built. It's still in the namespace.
3. Name your variables descriptively — you'll reference them in later calls:
   - `config_trees` not `t`
   - `usage_sites` not `results`
   - `type_definitions` not `data`
4. At the end of each call, print what variables are available for the next call:
   ```python
   print(f"Namespace: config_trees ({len(config_trees)} files), usage_sites ({len(usage_sites)} entries)")
   ```

**Anti-pattern: Redundant re-loading**
```python
# BAD: Call 2 re-reads files that Call 1 already loaded
with open("/workspace/config.py") as f:  # ALREADY IN NAMESPACE AS config_trees
    tree = ast.parse(f.read())

# GOOD: Reference existing namespace variable
for node in ast.walk(config_trees["config.py"]):
    ...
```

The namespace IS your working memory. Treat it like a persistent workspace, not a throwaway scratchpad.

## Error Handling

```python
import json, os

path = "/workspace/nonexistent.py"
if os.path.exists(path):
    with open(path) as f:
        content = f.read()
else:
    print(json.dumps({"error": f"File not found: {path}"}))
```

## Anti-Patterns

- Don't print raw file contents — process first, print summaries
- Don't ignore available packages — use ast, networkx, pandas, etc.
- Don't use PTC for simple single-file reads — use Read tool (faster)
- Don't exceed timeout — break into smaller ptc_execute calls
- Don't try to use Claude Code tools (Read, Grep, Glob) from inside PTC — write plain Python instead

## Packages

Your container has role-specific packages pre-installed in the image.
See your role-spec (auto-loaded from `role-specs/{role}.md`) for the exact list.

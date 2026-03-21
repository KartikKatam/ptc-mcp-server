# Delegation Skill & PTC Patterns -- Design Handoff

**Source session:** 2026-03-09/10
**Purpose:** Reference document for building the agent-delegation skill and updating the ptc-sandbox skill

---

## Part 1: Agent Delegation Skill

### Problem Statement

During the PTC benchmark session, the orchestrator needed to produce a handoff document capturing 7 open tasks with specific file paths, line numbers, field name mismatches, and reproduction steps. Instead of composing a precise prompt that front-loaded all the information it already possessed, the orchestrator spawned a handoff agent with a broad directive: "write a session handoff document covering open tasks."

The handoff agent then spent **37 tool calls** and approximately **175K context tokens** over **6 minutes** re-discovering information the orchestrator already had in its context window. Specifically:

- It read **25 files** to reconstruct the scoring bugs for tasks 35, 36, and 38 -- reading ground truth files, result files, and scorer source code to identify field name mismatches that the orchestrator had already diagnosed during the benchmark session.
- It re-explored the MCP server directory structure to document the session ID wiring gap, when the orchestrator already knew the exact files involved (`container_manager.py:228-231`, `pulse_cleanup.py:87-92`, `session_start.py`).
- It re-read `PROGRESS.md` and multiple experiment files to reconstruct the skill experiment findings, which the orchestrator had just finished analyzing.

With front-loaded context, the same handoff document could have been produced in an estimated **8-10 tool calls**, **~30K tokens**, and **2 minutes** -- the agent would only need to verify a few details and write the output file, rather than rebuilding the entire knowledge graph from scratch.

This is a systemic issue. Every time an orchestrator spawns a teammate with a vague prompt like "explore and summarize" or "write a report on X," the teammate wastes tool calls re-discovering what the orchestrator already knows. The orchestrator's default behavior is "here, go figure it out" when it should be "here is everything I know -- go execute on it." The delegation skill addresses this gap by providing templates, reasoning chains, and validation checklists that force the spawning agent to front-load its knowledge into the spawn prompt.

### Design: What the Skill Should Contain

#### 1. Delegation Prompt Template

When a spawning agent (typically the orchestrator) composes a `Task` prompt for a teammate, it MUST structure the prompt using this template:

```markdown
## Known Context

[Everything the spawner already knows that the delegate needs. This is the most
important section -- it eliminates re-discovery.]

### File Coordinates
- `/absolute/path/to/file.py` lines 683-715: scorer for task 35, checks `res_r.get("top_level_keys")` but PTC result uses `keys`
- `/absolute/path/to/other.py:228-231`: reads session ID from `~/.claude/.ptc-session-id`

### Findings / Decisions Already Made
- Task 38 scorer reads `ground_truth.get("functions", [])` but GT file uses `docstrings` key
- Both agents scored 0.000 despite having correct data
- V0 baseline already achieves 0.842 CoT accuracy -- no factor improved over it

### Relevant Context Packets
- Explorer context at `.claude/context/{feature}-context.json` covers modules X, Y, Z
- Research results at `.claude/research/{topic}.json` contain API docs for library W

---

## Unknowns

[What specifically the delegate needs to discover or verify. Be precise --
"verify that X is true" is better than "investigate X".]

- Verify that httpbin /ip returns a smaller payload than /user-agent (check both endpoints)
- Confirm the GT file for task 36 has `total_resolution_time_ms: 0` (suspected wrong)
- Check whether any other scorer functions have similar field name mismatch patterns

---

## PTC Hints

[When the delegate has access to PTC, tell it which files to load into the
namespace and what to extract. This prevents the delegate from using Read to
load entire files into its context window.]

- Load `/workspace/scripts/score_benchmark.py` into PTC namespace
- Extract: `elif` branches for task_id 35, 36, 38 from the `score_accuracy` function
- The AST at lines 683-775 contains all three scorers -- extract just those nodes
- Namespace variable `scorer_tree` will be available if you loaded the file in a previous call

---

## Output Contract

[Exact format and schema expected from the delegate.]

Write results to: `/absolute/path/to/output-file.md`

Format:
```json
{
  "tasks_fixed": [
    {
      "task_id": 35,
      "file": "/absolute/path/to/scorer.py",
      "line_range": [683, 715],
      "change_description": "Added fallback field read for top_level_keys",
      "before": "res_r.get('top_level_keys')",
      "after": "res_r.get('top_level_keys', res_r.get('keys', []))"
    }
  ],
  "verification": {
    "tests_passed": true,
    "re_scored": true,
    "new_report_path": "/absolute/path/to/report.md"
  }
}
```

---

## Scope Boundary

[What NOT to do. This prevents scope creep and wasted tool calls.]

- Do NOT re-read the full benchmark report -- all relevant data is in Known Context above
- Do NOT modify tasks other than 35, 36, 38
- Do NOT re-run the full benchmark -- only re-score
- Tool budget: aim for 10 or fewer tool calls
- Time budget: this should take under 3 minutes
- Ignore files in `/home/kartik/personal/ptc-benchmark/experiment/` -- not relevant to scoring fixes
```

#### 2. Pre-Delegation Reasoning Chain

Before creating a `Task` to spawn a teammate, the spawning agent MUST run through these 5 questions:

1. **What do I already know that the delegate needs?**
   List every fact, file path, line number, finding, and decision that the delegate will need. If you know the answer, include it -- do not make the delegate re-derive it.

2. **What has the explorer already mapped that I can give as coordinates (file:line)?**
   Check `.claude/context/*.json` for structure blocks, touchpoints, and file inventories. Translate these into absolute paths with line numbers. The explorer did the work already -- do not make the delegate repeat it.

3. **Can I reduce search space by giving specific paths instead of "find X"?**
   Instead of "find the config file," say `/home/user/project/src/config.py`. Instead of "look at the scoring code," say `/home/user/project/scripts/score_benchmark.py` lines 683-775, function `score_accuracy`, `elif` branches for task_id 35, 36, 38.

4. **Am I asking the delegate to discover or to execute?**
   Discovery tasks (explore, research, analyze) are expensive. Execution tasks (fix this bug at this line, write this file in this format) are cheap. If you already have the knowledge to turn a discovery task into an execution task, do so. The handoff agent example: "figure out the scoring bugs" (discovery, 37 calls) vs "fix these 3 field name mismatches at these exact lines" (execution, ~8 calls).

5. **Would PTC surgical extraction be more efficient than Read for what the delegate needs?**
   If the delegate needs 30 lines from an 800-line file and you know the line range, tell it to use PTC: `lines = open(path).readlines(); print(''.join(lines[339:371]))`. This keeps 32 lines in context instead of 800.

#### 3. Delegation Prompt Validation

Before sending the `Task`, verify the prompt against this checklist:

- [ ] **Absolute file paths**: Every file reference uses an absolute path (not "find the config" or "the scoring file")
- [ ] **Extraction targets specified**: Instead of "read the file," the prompt says what to extract ("the `score_accuracy` function," "lines 683-715," "the `elif` branches for task_id 35")
- [ ] **PTC vs Read guidance**: When the delegate needs partial content from large files, the prompt tells it to use PTC with line ranges or AST extraction
- [ ] **Output format specified with example**: The prompt includes the exact JSON schema, markdown structure, or file format expected, with a concrete example
- [ ] **Scope bounded**: The prompt specifies a file set (which files to touch), a time budget (rough estimate), and a tool budget (target call count)
- [ ] **Explorer context referenced**: If a context packet exists for the relevant feature/codebase, the prompt references it with its absolute path so the delegate reads it first instead of re-exploring
- [ ] **No vague discovery verbs**: The prompt does not use "explore," "investigate," "look into," or "figure out" when the spawner already has the information to be more specific

#### 4. Anti-Patterns with Before/After Examples

**Anti-pattern 1: "Go explore and find the problem"**

The spawner already knows the problem but delegates discovery instead of execution.

- Before: "Read the scoring files and figure out why tasks 35-38 are broken."
- After: "Tasks 35, 36, 38 have scoring bugs in `/home/kartik/personal/ptc-benchmark/scripts/score_benchmark.py`. Task 35 scorer at line 696 checks `res_r.get('top_level_keys')` but PTC result at `/home/kartik/personal/ptc-benchmark/ptc/task-35.json` uses `keys`. Task 36 scorer at line 732 checks `res_r.get('ipv4_address')` but PTC result uses `addresses` (a list). Task 38 scorer at line 763 reads `ground_truth.get('functions', [])` but the GT file at `/home/kartik/personal/ptc-benchmark/ground_truth/task_38_ground_truth.json` uses `docstrings` as the key. Fix the elif branches at these line numbers. Use PTC to verify: load the scorer file, parse with `ast`, extract the `score_accuracy` function, find elif branches for task_id 35, 36, 38."

**Anti-pattern 2: "Read everything and write a summary"**

The spawner asks for a broad summary when it needs specific data points.

- Before: "Read all the experiment results and write a summary of what we found."
- After: "The experiment ran 6 variants (V0-V5) on tasks 37-45. Results are at `/home/kartik/personal/ptc-benchmark/experiment/results/comparison-report.md`. Key findings to extract: (1) V0 baseline CoT accuracy average (should be 0.842), (2) delta for each variant vs V0 on CoT tasks, (3) IL+R interleaving rate per variant. Write a summary table to `/home/kartik/personal/ptc-benchmark/experiment/results/summary.md` with columns: Variant, CoT Accuracy, Delta vs V0, IL+R Rate, Recommendation."

**Anti-pattern 3: "Explore the codebase" (when explorer context already exists)**

The spawner re-triggers exploration when context packets from a previous exploration are still valid.

- Before: "Explore the ptc-server codebase to understand how containers are managed."
- After: "The codebase explorer already mapped the PTC server at `/home/kartik/.claude/mcp/ptc-server/`. Context is at `.claude/context/ptc-server-context.json`. Key files: `container_manager.py` (container lifecycle, volume mounts at line 249), `ipc_host.py` (Unix socket IPC, connection state at line 80), `server.py` (project root detection at lines 39-52), `pulse_cleanup.py` (session-based cleanup at lines 87-92). Read the context packet first. Only re-explore if it is missing information about {specific gap}."

**Anti-pattern 4: Spawning when the orchestrator could do it directly**

The spawner creates a teammate for a task that takes fewer tool calls than the spawn overhead.

- Before: Spawn a teammate to "check if the session ID file exists at `~/.claude/.ptc-session-id`."
- After: The orchestrator runs `Bash("ls -la ~/.claude/.ptc-session-id 2>/dev/null || echo 'NOT FOUND'")` directly. Spawn overhead (Task creation, agent initialization, skill loading, SendMessage routing) costs more than the single Bash call. Rule of thumb: if the task requires fewer than 3 tool calls and no LLM reasoning beyond what the orchestrator can do, do it yourself.

**Anti-pattern 5: Not specifying output format**

The delegate produces output in an unexpected format, requiring the orchestrator to re-parse or re-request.

- Before: "Analyze the benchmark results and tell me what you find."
- After: "Analyze the 45-task benchmark at `/home/kartik/personal/ptc-benchmark/report.json`. Write results to `/home/kartik/personal/ptc-benchmark/analysis.json` in this format:
  ```json
  {
    "ptc_wins": 30,
    "traditional_wins": 15,
    "token_reduction_pct": 49.1,
    "tasks_with_scoring_bugs": [35, 36, 38],
    "largest_ptc_advantage": {"task_id": 17, "margin": 0.314},
    "largest_traditional_advantage": {"task_id": 18, "margin": 0.216, "note": "inflated by orchestrator log contamination"}
  }
  ```
  Print only the summary line: `Analysis complete: {ptc_wins} PTC wins, {trad_wins} Traditional wins. Written to {path}.`"

#### 5. Skill File Structure

```
.claude/skills/agent-delegation/
  SKILL.md                    -- Core patterns, reasoning chain, template
  schemas/
    delegation.schema.json    -- Optional validation schema for delegation prompts
  specializations/
    ptc-delegation.md         -- PTC-specific: namespace hints, surgical extraction in prompts
    tdd-delegation.md         -- TDD-specific: test specs, chunk boundaries, pass gates
```

**SKILL.md** contains:
- The delegation prompt template (Section 1 above)
- The 5-question reasoning chain (Section 2 above)
- The validation checklist (Section 3 above)
- The 5 anti-patterns with before/after examples (Section 4 above)
- A "when to delegate vs do it yourself" decision heuristic

**specializations/ptc-delegation.md** contains:
- How to compose PTC hints in delegation prompts (which files to pre-load, AST extraction targets, namespace variables to reference)
- Surgical read patterns to include in delegation prompts when the delegate needs partial files
- How to tell a delegate to use PTC for verification before writing output

**specializations/tdd-delegation.md** contains:
- How to compose chunk implementation prompts with test specifications from the plan
- Pass A/B/C gate criteria to include in the prompt so the delegate knows when it is done
- How to reference previous chunk session logs for cross-chunk continuity

#### 6. Who Loads This Skill

| Agent | When | Why |
|-------|------|-----|
| orchestrator | Always (at workflow startup) | Primary delegator -- spawns all teammates |
| plan-architect | When creating chunk specs | Chunk specs become delegation prompts for chunk-coders |
| Any agent before calling Task | Before spawning a sub-agent | Even non-orchestrator agents may delegate sub-tasks |
| chunk-coder | NOT loaded | Leaf agent -- executes, does not delegate (unless sub-delegating, which is rare) |
| scribe | NOT loaded | Leaf agent -- commits, does not delegate |
| codebase-explorer | NOT loaded | Leaf agent -- explores, does not delegate |
| researcher | NOT loaded | Leaf agent -- researches, does not delegate |

### Evidence from This Session

The following data points from the PTC benchmark session inform the delegation skill design:

1. **Handoff agent waste:** 37 tool calls, ~175K context tokens, 6 minutes to write a document the orchestrator could have specified in a structured prompt. With front-loaded context (file paths, line numbers, field name mismatches, reproduction steps), estimated cost: 8-10 calls, ~30K tokens, 2 minutes. That is a **4x reduction in tool calls** and **6x reduction in tokens**.

2. **PTC skill experiment:** 6 variants x 9 tasks. The baseline V0 was already optimal at 0.842 average CoT accuracy. Explicit workflow instructions HURT accuracy: V1 (Interleave Trigger) reduced accuracy by -0.779, V4 (Namespace Continuity) by -0.818. The implication for delegation: tell agents WHAT to do and give them the data they need. Do NOT tell them HOW to structure their tool calls. The skill should be a reference library of patterns, not prescriptive workflow rules.

3. **Benchmark tool call comparison:** The PTC agent used 143 tool calls vs the Traditional agent's 320 for the same 45 tasks. The PTC agent's efficiency came from processing data inside containers and returning only summaries -- not from better delegation. If delegation were also optimized (front-loading coordinates), the PTC agent's call count could drop further because delegates would not need to re-discover file locations.

4. **Orchestrator spec already has the right instincts but no enforcement:** The orchestrator agent definition at `/home/kartik/personal/agentic_workflow/.claude/agents/orchestrator.md` says "Translate rich info_request fields into correspondingly rich task_assign instructions" and provides examples of structured task_assign messages. But this guidance is not enforced -- the orchestrator frequently falls back to vague prompts because there is no systematic checklist or template forcing it to exhaust its known context before delegating.

---

## Part 2: PTC Patterns for ptc-sandbox Skill Update

### Current Skill Gaps (from benchmark + experiment)

The current PTC skill at `/home/kartik/personal/agentic_workflow/skills/ptc-sandbox/SKILL.md` covers the basics: API signature, print discipline, state persistence, error handling, anti-patterns. But the 45-task benchmark and 6-variant skill experiment revealed 5 gaps where agents lack guidance for intermediate-complexity scenarios.

#### Gap 1: Surgical Read Pattern

The current skill says "Don't use PTC for simple single-file reads." But it does not teach the MIDDLE case: when you need 30 lines from an 800-line file and the explorer context tells you exactly where those lines are. This case is common -- the explorer mapped the codebase, the plan-architect identified the relevant functions, and the chunk-coder needs just those functions in context.

Pattern to add:

```python
# Scenario: Explorer context says "process_frame function at pipeline.py:340-370"
# The file is 800 lines. You need only 32 lines.

# DON'T: Read("pipeline.py") -- loads 800 lines into your context window
# DON'T: print(open("/workspace/pipeline.py").read()) -- same problem inside PTC

# DO: Surgical line extraction via PTC
with open("/workspace/pipeline.py") as f:
    lines = f.readlines()
# Print only the lines you need (0-indexed, so line 340 is index 339)
print("".join(lines[339:371]))  # 32 lines in context, not 800

# BONUS: The `lines` variable persists in namespace for later surgical reads
# from the same file without re-reading from disk.
```

When to use this pattern:
- You have a line range from explorer context, a plan, or a previous PTC call
- The file is longer than 200 lines
- You need less than 25% of the file

When NOT to use this pattern:
- The file is under 200 lines (just use Read tool -- less overhead)
- You need most of the file (Read tool is simpler)
- You do not have line coordinates (use AST extraction instead -- see below)

#### Gap 2: Surgical Edit Pattern

The current skill has no guidance on using PTC for edits. The standard Edit tool requires the agent to have the file content in its context window (from a prior Read) so it can specify the `old_string`. For large files, this loads hundreds of lines into context just to change one function.

Pattern to add:

```python
# Scenario: Modify a specific function in an 800-line file without loading the
# whole file into the agent's context window.

import ast

# Read the file inside PTC (stays in container, not in agent context)
with open("/workspace/src/pipeline.py") as f:
    source = f.read()

tree = ast.parse(source)

# Find the target function
for node in ast.walk(tree):
    if isinstance(node, ast.FunctionDef) and node.name == "process_frame":
        # Print just this function so the agent can see what it looks like
        print(f"Current function (lines {node.lineno}-{node.end_lineno}):")
        print(ast.unparse(node))
        break
```

Then in a follow-up PTC call after the agent decides what to change:

```python
import ast

with open("/workspace/src/pipeline.py") as f:
    source = f.read()

lines = source.splitlines(keepends=True)

# Replace lines 340-370 with the new implementation
new_function = '''def process_frame(self, frame: np.ndarray) -> ProcessResult:
    """Process a single frame through the pipeline."""
    validated = self._validate_input(frame)
    result = self._run_stages(validated)
    return ProcessResult(data=result, timestamp=time.time())
'''

# Replace the old function lines with the new ones
lines[339:370] = [new_function]

with open("/workspace/src/pipeline.py", "w") as f:
    f.writelines(lines)

print("Modified process_frame at lines 340-370")
print(f"New file length: {len(lines)} lines")
```

When to use this pattern:
- Modifying a known function/class in a file longer than 300 lines
- The agent has exact line numbers from explorer context or a previous PTC call
- The edit is mechanical (rename, add parameter, change return type) rather than requiring LLM reasoning about surrounding code

When NOT to use this pattern:
- The edit requires understanding surrounding context (use Read + Edit instead)
- The file is short enough that Read does not create context pressure
- Multiple interleaved edits are needed across the same file (use Read + multiple Edit calls)

#### Gap 3: Explorer Context to PTC Translation

No guidance exists on how to translate explorer context packets into PTC calls. The explorer generates structured coordinates (file paths, class names, line numbers, method lists) in JSON context packets. PTC should consume these coordinates directly.

Pattern to add:

```markdown
## Using Explorer Context with PTC

When you have explorer context (from `.claude/context/*.json`), translate
coordinates directly into PTC calls instead of re-reading files.
```

```python
import ast
import json

# Load the explorer context (small JSON, fine to read in PTC)
with open("/workspace/.claude/context/feature-context.json") as f:
    ctx = json.load(f)

# The context has structure blocks with file coordinates
# Example: {"file": "src/pipeline.py", "class": "Pipeline", "line": 45,
#           "methods": ["run", "validate", "process_frame"]}

for block in ctx.get("structure", {}).get("blocks", []):
    filepath = f"/workspace/{block['file']}"
    target_class = block.get("class")

    if target_class:
        with open(filepath) as f:
            tree = ast.parse(f.read())

        # Extract ONLY the target class, not the entire file
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name == target_class:
                methods = [
                    n.name for n in node.body
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                ]
                print(json.dumps({
                    "class": target_class,
                    "file": block["file"],
                    "line": node.lineno,
                    "methods": methods,
                    "method_count": len(methods)
                }))
                break
```

This gives the agent ONLY the data it needs from each file, filtered through the explorer's coordinates. The agent never sees the full 800-line file in its context window.

#### Gap 4: Cross-Task Namespace Reuse

The current skill mentions state persistence ("variables from previous ptc_execute calls survive in the same namespace") but does not teach how to leverage it across tasks in a workflow. The benchmark showed agents making redundant file reads because they did not realize data was already in the namespace from a previous call.

Pattern to add:

```markdown
## Namespace Strategy for Multi-Task Work

When working on multiple related tasks (e.g., implementing chunks from a plan,
analyzing several files in sequence, or running multi-step transformations):

1. First PTC call: Load all relevant files into namespace with descriptive names
2. Subsequent calls: Reference existing variables -- do NOT re-read files
3. Print a namespace inventory at end of each call for your own reference
```

```python
# Call 1: Initial load for a multi-file task
import ast
import json

trees = {}
sources = {}
target_files = [
    "/workspace/src/pipeline.py",
    "/workspace/src/config.py",
    "/workspace/src/stages/batch.py",
    "/workspace/src/stages/validate.py",
]

for path in target_files:
    with open(path) as f:
        source = f.read()
    sources[path] = source
    trees[path] = ast.parse(source)

print(json.dumps({
    "loaded": len(trees),
    "files": list(trees.keys()),
    "total_lines": sum(len(s.splitlines()) for s in sources.values())
}))
# Output: {"loaded": 4, "files": [...], "total_lines": 1847}
# Only this summary enters your context -- the 1847 lines stay in PTC
```

```python
# Call 2: Reuse loaded data WITHOUT re-reading from disk
# `trees` and `sources` are still in the namespace

pipeline_classes = [
    n for n in ast.walk(trees["/workspace/src/pipeline.py"])
    if isinstance(n, ast.ClassDef)
]
config_classes = [
    n for n in ast.walk(trees["/workspace/src/config.py"])
    if isinstance(n, ast.ClassDef)
]

print(json.dumps({
    "pipeline_classes": [c.name for c in pipeline_classes],
    "config_classes": [c.name for c in config_classes],
}))
# No file I/O needed -- everything was already loaded in Call 1
```

```python
# Call 3: Surgical extraction from already-loaded sources
# Need lines 340-370 from pipeline.py? Use the cached source:

lines = sources["/workspace/src/pipeline.py"].splitlines()
print("\n".join(lines[339:371]))
# 32 lines in context, zero disk reads
```

**Important caveat from the skill experiment:** Do NOT mandate namespace continuity as a rule. The V4 variant (Namespace Continuity) that told agents "never re-read, always use namespace" caused a -0.818 accuracy drop. Agents should use namespace reuse as a convenience when it makes sense, not as a constraint. Sometimes re-reading a file is the right choice (e.g., after modifying it in a previous call).

#### Gap 5: Enhanced Capabilities Awareness

The skill lists available packages but does not show agents WHEN to use them for code quality checks, verification, and pre-flight validation.

Patterns to add:

```python
# Complexity check before submitting code (radon package)
import json

try:
    import radon.complexity as rc
    with open("/workspace/src/module.py") as f:
        blocks = rc.cc_visit(f.read())
    high_complexity = [b for b in blocks if b.complexity > 10]
    print(json.dumps({
        "high_complexity_functions": [
            {"name": b.name, "complexity": b.complexity, "line": b.lineno}
            for b in high_complexity
        ],
        "total_functions": len(blocks),
        "max_complexity": max((b.complexity for b in blocks), default=0)
    }))
except ImportError:
    print(json.dumps({"error": "radon not available in this role spec"}))
```

```python
# Import validation -- check for circular imports
import ast
import json

with open("/workspace/src/new_module.py") as f:
    tree = ast.parse(f.read())

imports = []
for node in ast.walk(tree):
    if isinstance(node, ast.Import):
        for alias in node.names:
            imports.append({"type": "import", "module": alias.name, "line": node.lineno})
    elif isinstance(node, ast.ImportFrom):
        if node.module:
            imports.append({
                "type": "from",
                "module": node.module,
                "names": [a.name for a in node.names],
                "line": node.lineno
            })

print(json.dumps({"imports": imports, "count": len(imports)}))
# Agent can check these against the known dependency graph to detect cycles
```

```python
# Syntax verification before writing a file
code = '''
def process_batch(self, frames: list[np.ndarray]) -> BatchResult:
    """Process a batch of frames through the pipeline."""
    results = []
    for frame in frames:
        result = self.process_frame(frame)
        results.append(result)
    return BatchResult(items=results, count=len(results))
'''

try:
    compile(code, "<syntax_check>", "exec")
    print(json.dumps({"status": "ok", "message": "Syntax valid"}))
except SyntaxError as e:
    print(json.dumps({
        "status": "error",
        "message": str(e),
        "line": e.lineno,
        "offset": e.offset
    }))
```

```python
# Dependency graph analysis (networkx package)
import ast
import json
import os
import networkx as nx

G = nx.DiGraph()

for root, _, files in os.walk("/workspace/src"):
    for fname in files:
        if fname.endswith(".py"):
            path = os.path.join(root, fname)
            module = path.replace("/workspace/", "").replace("/", ".").replace(".py", "")
            G.add_node(module)

            with open(path) as f:
                try:
                    tree = ast.parse(f.read())
                except SyntaxError:
                    continue

            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    G.add_edge(module, node.module)

cycles = list(nx.simple_cycles(G))
print(json.dumps({
    "modules": G.number_of_nodes(),
    "import_edges": G.number_of_edges(),
    "circular_imports": len(cycles),
    "cycles": [list(c) for c in cycles[:10]]  # limit output
}))
```

#### Gap 6: Prefer PTC Over Bash for Data Exploration

Agents frequently default to `python3 -c "..."` via Bash for quick JSON inspection, field checking, and data comparison. This is consistently worse than PTC for anything beyond a single throwaway command:

**The anti-pattern (observed in this session):**
```bash
# Call 1: Check report structure
python3 -c "import json; r = json.load(open('report.json')); print(list(r.keys()))"

# Call 2: Wrong key name, retry
python3 -c "import json; r = json.load(open('report.json')); print(list(r['ptc_scores'][0].keys()))"

# Call 3: Now check scores for specific tasks
python3 -c "import json; r = json.load(open('report.json')); ..."

# Call 4: Compare with ground truth
python3 -c "import json; gt = json.load(open('ground_truth/task_38_ground_truth.json')); ..."

# Call 5: Compare with TRAD results
python3 -c "import json; t = json.load(open('traditional/task-38.json')); ..."

# Call 6: Cross-reference function names
python3 -c "import json; gt = ...; ptc = ...; trad = ...; ..."
```

6 Bash calls, each re-importing json, re-reading files, zero shared state. Each call's output enters the agent's context, and each call requires the agent to re-specify file paths and import statements.

**The correct pattern (PTC):**
```python
# Call 1: Load everything into persistent namespace
import json

report = json.load(open('/workspace/report.json'))
gt = {tid: json.load(open(f'/workspace/ground_truth/task_{tid}_ground_truth.json'))
      for tid in [35, 36, 38]}
ptc = {tid: json.load(open(f'/workspace/ptc/task-{tid}.json'))
       for tid in [35, 36, 38]}
trad = {tid: json.load(open(f'/workspace/traditional/task-{tid}.json'))
        for tid in [35, 36, 38]}

print(json.dumps({
    "report_keys": list(report.keys()),
    "score_keys": list(report['ptc_scores'][0].keys()),
    "gt38_keys": list(gt[38].keys()),
    "gt38_uses_docstrings": "docstrings" in gt[38],
    "gt38_uses_functions": "functions" in gt[38],
}, indent=2))
```

```python
# Call 2: Deep comparison -- all data already in namespace
for tid in [35, 36, 38]:
    ptc_s = next(s for s in report['ptc_scores'] if s['task_id'] == tid)
    trad_s = next(s for s in report['traditional_scores'] if s['task_id'] == tid)
    gt_funcs = gt[tid].get('functions', gt[tid].get('docstrings', []))
    ptc_funcs = ptc[tid].get('functions', ptc[tid].get('docstrings', []))
    trad_funcs = trad[tid].get('functions', trad[tid].get('docstrings', []))
    gt_names = {f.get('name', f.get('function_name', '')) for f in gt_funcs}
    ptc_names = {f.get('name', f.get('function_name', '')) for f in ptc_funcs}
    trad_names = {f.get('name', f.get('function_name', '')) for f in trad_funcs}
    print(f"Task {tid}: GT={len(gt_funcs)}, PTC={len(ptc_funcs)}, TRAD={len(trad_funcs)}, "
          f"GT∩PTC={len(gt_names & ptc_names)}, GT∩TRAD={len(gt_names & trad_names)}")
```

2 PTC calls instead of 6 Bash calls. Zero re-reads. If a third question arises, the namespace still has `report`, `gt`, `ptc`, `trad` ready to go.

**Decision heuristic -- when to use PTC vs Bash for Python:**

| Scenario | Use |
|----------|-----|
| Single command, no follow-up likely (e.g., `pip install`, `pytest`) | Bash |
| Inspecting one field from one file, truly one-shot | Either (Bash marginally simpler) |
| Comparing data across 2+ files | PTC |
| Iterative exploration (check structure → drill into fields → cross-reference) | PTC |
| Any task where you might need the data again in a later call | PTC |
| JSON/CSV/data wrangling with potential retries on key names | PTC |

**Rule of thumb:** If you find yourself writing `import json; data = json.load(open(...))` in a Bash `python3 -c` call, you should be using PTC instead. The persistent namespace eliminates re-reads, and the structured print output is cleaner than shell-quoted Python strings.

### Skill Experiment Results Summary

The 6-variant factor ablation study tested what PTC skill prompt additions improve interleaved chain-of-thought behavior. Full results are at `/home/kartik/personal/ptc-benchmark/experiment/results/comparison-report.md`.

| Variant | Factor | CoT Accuracy Avg | Delta vs V0 | IL+R Rate | Key Finding |
|---------|--------|----------------:|------------:|:---------:|-------------|
| V0 | Baseline (current skill) | 0.842 | -- | 7/9 | Already interleaves naturally; highest accuracy |
| V1 | Interleave Trigger | 0.062 | -0.779 | 6/9 | Most prescriptive = most harmful; agents confused by mode-switching instructions |
| V2 | Between-Call Reasoning | 0.608 | -0.234 | 9/9 | Moderate harm overall; minor benefits on tasks 38 and 43 |
| V3 | Structured Print-Back | 0.664 | -0.178 | 9/9 | Least harmful; could be added lightly as optional guidance |
| V4 | Namespace Continuity | 0.024 | -0.818 | 6/9 | Severely harmful; agents over-constrained state management, introduced accumulation errors |
| V5 | All Factors Combined | 0.470 | -0.371 | 9/9 | Worse than best single factor (SP); factor interactions degrade accuracy |

**Key implication for skill design:** Do not tell agents HOW to structure PTC calls. Instead, give them PATTERNS and let them choose. The skill should be a reference library of patterns, not a prescriptive workflow. The gaps identified above (surgical read, surgical edit, explorer integration, namespace reuse, quality checks) should be added as reference documents -- available when needed, not mandated for every call.

**The one exception:** Task 45 (test coverage analysis) was the only task where V5 (all factors, 0.687) substantially outperformed V0 (0.175). This suggests that for exceptionally complex multi-step tasks requiring deep cross-referencing, additional scaffolding may help. The SP (Structured Print-Back) pattern could be offered as an OPTIONAL technique for complex tasks, not a requirement.

### Recommended Skill Update Plan

The following changes should be made to the PTC sandbox skill at `/home/kartik/personal/agentic_workflow/skills/ptc-sandbox/`:

1. **Add `references/surgical-patterns.md`** -- Gaps 1 and 2 (surgical read and surgical edit patterns). Include the line-range extraction pattern, the AST-based function extraction pattern, and the in-container edit pattern. Mark all as "use when appropriate" not "always do this."

2. **Add `references/explorer-integration.md`** -- Gap 3 (translating explorer context packets to PTC calls). Show how to load context JSON, iterate over structure blocks, and use file coordinates for targeted AST extraction.

3. **Update `references/code-patterns.md`** -- Gap 4 (namespace reuse across tasks). Add a section on namespace strategy for multi-file workflows. Include the caveat from the V4 experiment: namespace reuse is a convenience, not a mandate.

4. **Add `references/quality-checks.md`** -- Gap 5 (radon complexity, syntax verification, import validation, dependency graph analysis). Include when-to-use guidance for each pattern.

5. **Update `SKILL.md`** -- Light mention of the Structured Print-Back pattern from the experiment. Frame it as: "For complex multi-step analysis tasks, you MAY print structured self-reasoning fields between PTC calls to maintain coherence. This is OPTIONAL -- the baseline behavior (natural interleaving without explicit structure) is already effective for most tasks."

6. **Do NOT add to the skill:**
   - Interleave trigger instructions (V1: -0.779 accuracy delta)
   - Between-call reasoning mandates (V2: -0.234 accuracy delta)
   - Namespace continuity rules (V4: -0.818 accuracy delta)
   - Any prescriptive "always do X between PTC calls" rules

The existing anti-patterns file at `/home/kartik/personal/agentic_workflow/skills/ptc-sandbox/references/anti-patterns.md` and the routing findings at `/home/kartik/personal/agentic_workflow/skills/ptc-sandbox/agentic_workflow/agent-routing-benchmark-findings.md` already cover the benchmark-derived routing heuristics (when to use PTC vs Grep/Read, large output handling, connection recovery, semantic vs exact filtering). These do not need changes.

---

## Part 3: How Delegation Skill and PTC Skill Connect

The delegation skill and PTC skill address different stages of the same pipeline. The delegation skill tells agents WHAT context to include when spawning teammates. The PTC skill tells agents HOW to use PTC containers efficiently once they are working. Together, they create an efficiency pipeline:

```
1. Explorer generates context packets
   Output: .claude/context/*.json with file coordinates, symbol maps, line ranges

2. Orchestrator delegates using delegation skill template
   The template forces front-loading of explorer coordinates into the spawn prompt:
   "Pipeline class at src/pipeline.py:45, methods: run, validate, process_frame"

3. Delegate uses PTC skill patterns
   With coordinates from the prompt, the delegate uses surgical extraction:
   lines[44:100] or ast.walk(tree) targeting Pipeline class
   Result: 56 lines in context, not 800

4. Result: minimal tool calls, minimal context consumption, maximum precision
```

Without the delegation skill, the pipeline breaks at step 2:
- Orchestrator sends vague prompt: "look at the pipeline code"
- Delegate has no coordinates, so it uses Read to load entire files
- Context bloat: 800 lines loaded when 56 were needed
- Tool call waste: 3-5 Read calls to locate the relevant code
- Net cost: 25+ extra tool calls, 100K+ extra context tokens (as seen in the handoff agent example)

Without the PTC skill patterns, the pipeline breaks at step 3:
- Delegate has good coordinates from the delegation prompt
- But it uses Read tool anyway (no guidance on surgical extraction)
- The entire 800-line file enters the agent's context window
- PTC's token-saving potential is wasted

With both skills loaded:
- Delegate gets coordinates (delegation skill ensured they were in the prompt)
- Delegate uses PTC surgical extraction (PTC skill taught the pattern)
- Only 56 relevant lines enter context
- Total cost: 2-3 PTC calls instead of 25+ Read/Grep calls

The combined effect compounds across a workflow session. In a typical 4-chunk implementation cycle with re-exploration between chunks, the delegation skill saves tool calls at 4 spawn points (explorer, planner, 2 chunk-coders) and the PTC skill saves context tokens at every file-reading step within each teammate's execution. Conservative estimate from benchmark data: the delegation skill alone would have reduced the handoff agent's 37 calls to ~10. The PTC skill's surgical patterns would further reduce each call's context cost by 50-80% (loading 30-line excerpts instead of full files). Together, a task that consumed 175K tokens could be done in under 20K.

---

## File References

| File | Purpose | Path |
|------|---------|------|
| Current PTC skill | Base to update | `/home/kartik/personal/agentic_workflow/skills/ptc-sandbox/SKILL.md` |
| Anti-patterns | Extend with new patterns | `/home/kartik/personal/agentic_workflow/skills/ptc-sandbox/references/anti-patterns.md` |
| Code patterns | Add namespace reuse | `/home/kartik/personal/agentic_workflow/skills/ptc-sandbox/references/code-patterns.md` |
| Routing findings | Benchmark evidence for routing heuristics | `/home/kartik/personal/agentic_workflow/skills/ptc-sandbox/agentic_workflow/agent-routing-benchmark-findings.md` |
| Skill experiment | V0-V5 variant results | `/home/kartik/personal/ptc-benchmark/experiment/results/comparison-report.md` |
| Benchmark report | 45-task PTC vs Traditional comparison | `/home/kartik/personal/ptc-benchmark/report.md` |
| Benchmark report (JSON) | Machine-readable results | `/home/kartik/personal/ptc-benchmark/report.json` |
| Session handoff | Open tasks and file locations | `/home/kartik/personal/ptc-benchmark/SESSION-HANDOFF.md` |
| Workflow CLAUDE.md | Agent/skill definitions and workflow overview | `/home/kartik/personal/agentic_workflow/.claude/CLAUDE.md` |
| Orchestrator spec | Delegation patterns, model assignments, communication rules | `/home/kartik/personal/agentic_workflow/.claude/agents/orchestrator.md` |
| Workflow orchestration skill | Prerequisite checks, parallel coordination, state save/resume | `/home/kartik/personal/agentic_workflow/.claude/skills/workflow-orchestration/SKILL.md` |

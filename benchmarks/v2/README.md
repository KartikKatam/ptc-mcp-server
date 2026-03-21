# PTC Benchmark Suite

Benchmark harness for evaluating PTC (sandboxed execution) vs traditional Claude Code tool usage across 45 codebase analysis tasks.

## Results Summary

**PTC wins 32 out of 45 tasks** against traditional tool-based approaches.

| Metric | PTC | Traditional | Improvement |
|--------|-----|-------------|-------------|
| Total tokens consumed | 424,166 | 832,595 | **49% reduction** |
| Total tool calls | 143 | 320 | **55% fewer** |
| Tasks won | 32 | 13 | |

See `results/ptc-vs-traditional.md` for the full per-task breakdown.

## How the Benchmark Works

### Task Categories

45 tasks across increasing complexity:

- **Tasks 1-9**: Single-file analysis, cold start overhead, batch reads
- **Tasks 10-18**: Multi-file aggregation, iterative refinement, deep analysis
- **Tasks 19-27**: Cross-codebase search, call graphs, error recovery
- **Tasks 28-36**: Concurrent analysis, inter-agent coordination, networking
- **Tasks 37-45**: Pattern search, code tracing, validation rule extraction

### Scoring

Each task is scored on 7 dimensions with these weights:

| Dimension | Weight | Description |
|-----------|--------|-------------|
| `context_tokens` | 25% | Total tokens consumed (lower is better) |
| `accuracy` | 25% | Correctness vs ground truth |
| `completeness` | 15% | How much of the expected output was found |
| `tool_calls` | 10% | Number of tool invocations (lower is better) |
| `wall_clock` | 10% | Execution time (lower is better) |
| `structural_fidelity` | 10% | Output format matches expected schema |
| `synthesis_depth` | 5% | Quality of cross-referencing and analysis |

### Running Your Own Benchmark

1. **Prepare a target codebase** — any Python project works. Place it in a `target-codebase/` directory.

2. **Adapt task prompts** — edit `scripts/task_prompts.json` to reference files in your codebase. Tasks are generic (e.g., "find all dataclasses", "map imports") but `files_hint` paths need updating.

3. **Generate ground truth** — run tasks manually and save expected outputs:
   ```bash
   python scripts/generate_ground_truth.py
   ```

4. **Run benchmark** — execute each task twice: once with PTC, once with traditional tools. The `hooks/benchmark_post_tool.py` hook logs tool calls to JSONL.

5. **Score results**:
   ```bash
   python scripts/score_benchmark.py
   ```
   Produces `report.json` and `report.md`.

## Skill Ablation Study

We also ran a 6-variant ablation study testing different skill prompting strategies for PTC usage. See `results/skill-ablation-study.md` for the full analysis.

Key finding: the baseline PTC skill (no special prompting) already achieves the best accuracy (0.892 overall). Adding explicit interleaving or namespace management instructions actually hurt performance.

## File Structure

```
benchmark/
  scripts/
    score_benchmark.py          # Scoring engine
    generate_ground_truth.py    # Ground truth generator
    task_prompts.json           # 27 core analysis tasks
    task_prompts_network.json   # 9 network/API tasks
    task_prompts_write.json     # 9 code generation tasks
  hooks/
    benchmark_session.py        # SessionStart hook for environment verification
    benchmark_post_tool.py      # PostToolUse hook for tool call logging
  results/
    ptc-vs-traditional.md       # Full 45-task comparison report
    skill-ablation-study.md     # 6-variant skill prompting experiment
```

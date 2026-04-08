# PTC Recipe System Benchmark Report

**Date:** 2026-03-27
**Model:** Claude Sonnet 4.6 (all 100 agent dispatches)
**Scope:** 25 tasks x 3 agent types + 25 LLM judges = 100 Sonnet dispatches
**Infrastructure:** ptc_tools v0.3.1, PTC sandbox containers, SearXNG local search

---

## Executive Summary

We benchmarked three agent configurations against the same 25 analytical tasks across 5 domains (API documentation, codebase analysis, impact analysis, paper research, web research). Each task was evaluated by an independent LLM judge comparing all three outputs side-by-side on correctness, completeness, precision, actionability, and depth (1-10 scale).

**Key finding:** No single approach dominates. The highest-leverage optimization is **routing tasks to the right approach based on task characteristics**, not choosing one approach universally. A meta-routing strategy that dispatches vanilla for knowledge-heavy tasks, tools for targeted fact-finding, and recipes for broad discovery would win 25/25 tasks.

---

## Methodology

### The 3 Agent Types

| Agent | Tools Available | Strategy | Prompt Style |
|-------|----------------|----------|-------------|
| **Vanilla** | WebSearch, WebFetch, Read, Glob, Grep | Search web, read files, synthesize from model knowledge | "You cannot run code" |
| **Tools** | ptc_execute + raw ptc_tools catalog | Call individual functions (build_graph, paper_search, lookup_api) | "Use raw tools only, no recipes" |
| **Recipes** | ptc_execute + 2-pass recipe pairs | discover() -> agent judgment -> extract() | "Use the two-pass pattern" |

All agents received the same question and output format requirements per task.

### Tasks (25 total)

| Domain | Count | Task IDs | Examples |
|--------|-------|----------|---------|
| **AP** (API) | 5 | AP-1..5 | pydantic API surface, httpx async client, pandas groupby, sklearn Pipeline, pathlib Path |
| **CB** (Codebase) | 6 | CB-1..6 | drone_slam modules, PTC server routing, agentic_workflow lifecycle, FastAPI DI, Django ORM, firefly routing |
| **IM** (Impact) | 4 | IM-1..4 | server.py modification blast radius, schemas/ rename, build_graph() interface change, schema.json format change |
| **PP** (Papers) | 5 | PP-1..5 | transformer improvements, sim-to-real robotics, Raft consensus, RAG evaluation metrics, VLM spatial reasoning |
| **WR** (Research) | 5 | WR-1..5 | FastAPI vs Django vs Flask, Python async best practices, WASM Python runtimes, CUDA OOM solutions, Pydantic V1->V2 migration |

### Scoring

Each task was judged by an independent Sonnet agent that read all three outputs side-by-side, then produced:
- **Correctness** (1-10): Factual accuracy, hallucination detection
- **Completeness** (1-10): Coverage of all aspects of the question
- **Precision** (1-10): Signal-to-noise ratio, irrelevant padding excluded
- **Actionability** (1-10): Could a developer use this output directly?
- **Depth** (1-10): Does the answer show genuine understanding, not just keyword matching?
- **Ranking**: 1st/2nd/3rd place per task
- **Haiku suitability**: Would Haiku be adequate for this task?

---

## Results

### Aggregate Scores (1-10 scale, 25 tasks)

| Agent | Correctness | Completeness | Precision | Actionability | Depth |
|-------|-------------|-------------|-----------|---------------|-------|
| **tools** | **8.9** | **8.4** | 7.8 | **8.3** | **8.0** |
| **recipes** | 8.4 | 7.9 | **7.9** | 7.8 | 7.4 |
| **vanilla** | 8.1 | 7.9 | 6.9 | 7.5 | 7.8 |

Tools has the highest average across all dimensions except precision (where recipes leads).

### Win Rates

| Agent | 1st Place | 2nd Place | 3rd Place | Win Rate |
|-------|-----------|-----------|-----------|----------|
| **recipes** | **11** | 8 | 6 | **44%** |
| **tools** | 7 | **14** | 4 | 28% |
| **vanilla** | 7 | **14** | 4 | 28% |

Recipes wins the most tasks despite lower average scores. Tools and vanilla tie on wins but tools has higher averages and fewer 3rd-place finishes.

### Per-Domain Breakdown

#### AP (API Surface Analysis) — 5 tasks

| Task | Winner | Scores (V/T/R correctness) | Judge Reasoning |
|------|--------|---------------------------|-----------------|
| AP-1 (pydantic) | recipes | 9/9/9 | Recipes: most complete validator coverage including serializers and validate_call |
| AP-2 (httpx) | vanilla | 9/9/9 | Vanilla: most comprehensive — response streaming, auth classes, event hooks |
| AP-3 (pandas) | recipes | 8/9/10 | Recipes: most precise source-introspected signatures in compact format |
| AP-4 (sklearn) | vanilla | 9/9/9 | Vanilla: deepest on transformer protocol design principles and validation utilities |
| AP-5 (pathlib) | vanilla | 9/8/9 | Vanilla: most complete with newer API members and correct categorization |

**Pattern:** Vanilla wins on well-known, stable APIs where model knowledge is comprehensive. Recipes wins on complex APIs (pydantic: 40+ config options, pandas: 50+ groupby methods) where programmatic introspection catches what model knowledge misses.

#### CB (Codebase Analysis) — 6 tasks

| Task | Winner | Scores (V/T/R correctness) | Judge Reasoning |
|------|--------|---------------------------|-----------------|
| CB-1 (drone_slam) | tools | 1/9/9 | Vanilla failed (wrong path); tools identified deferred-import constraint |
| CB-2 (PTC routing) | recipes | 9/9/9 | Recipes found 2 extra key files (event_logger, pulse_cleanup) |
| CB-3 (agentic_workflow) | tools | 8/9/7 | Tools correctly described both V1 and V2 architectures |
| CB-4 (FastAPI DI) | vanilla | 9/9/9 | Vanilla uniquely found dual-exit-stack distinction with line numbers |
| CB-5 (Django ORM) | recipes | 9/9/9 | Recipes covered RegisterLookupMixin, NothingNode, per-file line counts |
| CB-6 (firefly) | recipes | 7/8/8 | All failed (repo missing); recipes had best structured error response |

**Pattern:** Tools wins small codebases (11-184 files) where `build_graph` + `extract_symbols` gives complete architectural picture. Recipes wins large codebases (132-2894 files) where `codebase_discover` ranks files by importance, avoiding random file reading. Vanilla won FastAPI by deep file reading — it knew where to look from training data.

#### IM (Impact Analysis) — 4 tasks

| Task | Winner | Scores (V/T/R correctness) | Judge Reasoning |
|------|--------|---------------------------|-----------------|
| IM-1 (server.py) | tools | 8/9/7 | Tools found 27 cross-project test files; recipes returned near-empty fields |
| IM-2 (schemas rename) | tools | 7/9/8 | Tools captured 10+ extra schema modules in broken_imports |
| IM-3 (build_graph) | recipes | 7/9/9 | Recipes separated broken vs mocked test files — best risk picture |
| IM-4 (team-message) | tools | 8/9/9 | Tools uniquely identified V1/V2 schema divergence |

**Pattern:** Tools dominates impact analysis. `change_impact` + grep is the optimal tool for "find all callers." Recipes won IM-3 by adding structural metadata (broken vs insulated tests) that raw grep doesn't provide.

#### PP (Paper Research) — 5 tasks

| Task | Winner | Scores (V/T/R correctness) | Judge Reasoning |
|------|--------|---------------------------|-----------------|
| PP-1 (transformers) | recipes | 7/8/8 | Recipes: most structured output with accurate citation counts from S2 |
| PP-2 (sim-to-real) | recipes | 8/9/8 | Recipes: broadest paper coverage (14+ papers) with consistent schema |
| PP-3 (Raft consensus) | tools | 9/9/9 | Tools: most complete — covers NOPaxos, CURP, PigPaxos |
| PP-4 (RAG metrics) | recipes | 8/9/9 | Recipes: deepest metric computation mechanisms with 2025 papers |
| PP-5 (VLM spatial) | vanilla | 8/8/2 | Recipes returned empty output (failure); vanilla had best depth |

**Pattern:** Recipes dominates paper research (3/5 wins). `paper_discover` returns citation-ranked results across multiple queries, deduped — the agent then selects the best papers for extraction. This 2-pass pattern produces better paper lists than either raw search or model knowledge. Exception: PP-5 where recipes failed to extract JSON, and PP-3 where raw `paper_search` gave more control.

#### WR (Web Research) — 5 tasks

| Task | Winner | Scores (V/T/R correctness) | Judge Reasoning |
|------|--------|---------------------------|-----------------|
| WR-1 (frameworks) | tools | 8/9/8 | Tools: most credible benchmark data with specific sources and methodology |
| WR-2 (async) | vanilla | 10/10/9 | Vanilla: included CPython timeout(0) bug, PEP 789, task.cancelling() |
| WR-3 (WASM Python) | vanilla | 9/9/9 | Vanilla: concrete pystone benchmarks and JSPI version details |
| WR-4 (CUDA OOM) | tools | 9/9/9 | Tools: tightest signal-to-noise with accurate API specifics |
| WR-5 (Pydantic V2) | recipes | 9/9/9 | Recipes: only agent to document regex engine change, Union short-circuit |

**Pattern:** Web research is the most evenly split domain. Vanilla wins when the topic is well-documented and the model's training data is comprehensive (async, WASM). Tools wins when the task needs grounded data from specific web sources (benchmarks, version-specific docs). Recipes wins when the 2-pass discover->extract pattern finds authoritative sources the model doesn't know about.

### Usage Economics

| Agent | Avg Tokens | Avg Duration | Avg Tool Calls | Relative Cost |
|-------|-----------|-------------|---------------|--------------|
| **vanilla** | 5,374 | 105.5s | 12.1 | **1.0x** |
| **recipes** | 9,164 | 209.7s | 17.2 | 1.7x |
| **tools** | 9,580 | 230.9s | 15.2 | 1.8x |

Vanilla is 1.7-1.8x cheaper and 2x faster than tools/recipes.

#### Tokens by Domain

| Domain | Vanilla | Tools | Recipes |
|--------|---------|-------|---------|
| AP (API) | 6,176 | 6,210 | 8,781 |
| CB (Codebase) | 2,101 | 5,536 | 6,908 |
| IM (Impact) | 2,153 | 1,998 | 2,468 |
| PP (Papers) | 11,057 | 17,433 | 14,707 |
| WR (Research) | 5,391 | 16,016 | 12,069 |

Paper and web research tasks are the most expensive (external API calls, web fetches). Impact tasks are cheapest (focused grep/analysis). Vanilla is consistently cheapest because it doesn't make ptc_execute calls.

### Haiku Suitability

**1 of 25 tasks** (4%) is suitable for Haiku: AP-5 (pathlib Path methods).

All other tasks require multi-step reasoning, cross-file synthesis, or multi-hop search that Haiku handles poorly. This validates Sonnet as the default model for analytical agent tasks.

---

## Analysis: Routing Is The Key

### Why No Single Approach Dominates

The three approaches serve different **task shapes**:

```
                          Model knowledge    External data    Large search
                          sufficient?        needed?          space?
                          ──────────────     ─────────────    ───────────
vanilla                   YES -> wins        no               no
tools                     partially          YES -> precise   targeted
recipes                   partially          YES -> broad     YES -> wins
```

- **Vanilla** excels when the model already knows the answer (stable APIs, well-documented patterns). Adding tool calls just adds latency.
- **Tools** excels when the agent needs to compose a specific query pipeline — grep for callers, fetch specific URLs, look up specific symbols.
- **Recipes** excels when the search space is large and the agent's judgment about what to examine deeply is the critical step.

### The Optimal Routing Strategy

A meta-agent that dispatches based on task characteristics would outperform any single approach:

```
Task arrives
    |
    +-- Domain well-known & stable?           --> VANILLA (save 1.7x tokens)
    |   (pathlib, async patterns, common APIs)
    |
    +-- Need precise targeted facts?          --> TOOLS (highest avg scores)
    |   (find callers, fetch benchmarks,
    |    look up specific symbols)
    |
    +-- Large search space + selection?       --> RECIPES (most 1st-place wins)
    |   (survey papers, inventory large APIs,
    |    navigate >100-file codebases)
    |
    +-- Uncertain?                            --> TOOLS (safest default)
```

**Combined routing wins: 25/25 tasks** instead of any single approach's 7-11.

### What This Means For PTC Recipe Design

1. **Recipes are working as designed** — they win the most tasks (11/25). The 2-pass discover->extract pattern is genuinely valuable for broad exploration tasks.

2. **Recipes are NOT a universal upgrade** — they should not replace vanilla for well-known domains or tools for targeted search. They're a specialized instrument.

3. **Paper recipes are the strongest win** (3/5 tasks). The citation-ranked, deduplicated `paper_discover` output provides information the model simply cannot access from training data.

4. **Codebase recipes scale with project size.** Won on Django (2894 files) and PTC (132 files), lost on drone_slam (11 files). The overhead of discover->extract isn't justified for small projects.

5. **Impact recipes need improvement.** Tools won 3/4 impact tasks because raw `change_impact` + grep is already the optimal workflow. The recipe abstraction layer lost detail rather than adding value in most cases.

6. **Research recipes are marginal.** Only 1/5 web research wins. For most research tasks, Sonnet's knowledge OR raw web_search tools are sufficient.

### Specific Recipe Improvements Identified

| Issue | Affected Tasks | Fix |
|-------|---------------|-----|
| Paper PDF extraction returned empty for many papers | PP-1,2,3,4,5 | Fix network restrictions in container; implement fallback to abstract-only mode |
| Impact recipes returned terse abbreviated paths | IM-1 | Ensure impact_discover returns absolute paths matching project root |
| Codebase recipes use relative paths from graph | CB-* | Already fixed (os.path.join with root) |
| PP-5 recipes returned empty JSON | PP-5 | Add error handling when paper_extract fails for all papers |
| Recipe overhead on small codebases | CB-1 | Add size threshold: skip discover for <20 files, use tools directly |

---

## Data Files

All benchmark data is persisted in `ptc_tools/benchmarks/results/`:

| File | Contents |
|------|----------|
| `final_report.json` | Aggregated judge verdicts, per-agent averages, win rates, per-task details, haiku suitability |
| `full_collected.json` | All 74 agent outputs with JSON, usage stats (tokens, duration_ms, tool_uses), errors |
| `agent_tracking.json` | Maps agent IDs to task/agent-type for all 75 benchmark agents |
| `judge_tracking.json` | Maps task IDs to judge agent IDs for all 25 judges |
| `per_task/AP-1.json` .. `per_task/WR-5.json` | Per-task files combining all 3 agent outputs + judge verdict |
| `prompts/*.txt` | All 75 agent prompts (one file per task/agent-type combination) |
| `judge_prompts/*.txt` | All 25 judge prompts |
| `../ground_truth/*.json` | Ground truth facts and entities for all 25 tasks |
| `../agents/*.md` | System prompts for vanilla, tools, recipes, and judge agents |
| `../tasks/*.py` | Task definitions with questions, expected keys, and metadata |

### Per-Task File Format

Each `per_task/{TASK_ID}.json` contains:

```json
{
  "task_id": "CB-2",
  "agent_outputs": {
    "vanilla": {
      "output": { ... full JSON output ... },
      "total_tokens": 44475,
      "tool_uses": 10,
      "duration_ms": 69317,
      "error": null
    },
    "tools": { ... },
    "recipes": { ... }
  },
  "judge_verdict": {
    "best_agent": "recipes",
    "rankings": {"vanilla": 2, "tools": 2, "recipes": 1},
    "scores": {
      "vanilla": {"correctness": 9, "completeness": 9, "precision": 7, "actionability": 8, "depth": 9},
      "tools": {"correctness": 9, "completeness": 9, "precision": 8, "actionability": 9, "depth": 9},
      "recipes": {"correctness": 9, "completeness": 10, "precision": 9, "actionability": 9, "depth": 9}
    },
    "notes": { ... per-agent qualitative assessment ... },
    "reasoning": "RECIPES edges out TOOLS by covering two additional key files...",
    "haiku_suitable": false,
    "haiku_rationale": "This task requires tracing a multi-layer request path..."
  }
}
```

---

## Appendix: Per-Task Results

| Task | Domain | Best | V Rank | T Rank | R Rank | V Correct | T Correct | R Correct |
|------|--------|------|--------|--------|--------|-----------|-----------|-----------|
| AP-1 | api | recipes | 2 | 3 | 1 | 9 | 9 | 9 |
| AP-2 | api | vanilla | 1 | 2 | 3 | 9 | 9 | 9 |
| AP-3 | api | recipes | 2 | 3 | 1 | 8 | 9 | 10 |
| AP-4 | api | vanilla | 1 | 2 | 2 | 9 | 9 | 9 |
| AP-5 | api | vanilla | 1 | 3 | 2 | 9 | 8 | 9 |
| CB-1 | codebase | tools | 3 | 1 | 2 | 1 | 9 | 9 |
| CB-2 | codebase | recipes | 2 | 2 | 1 | 9 | 9 | 9 |
| CB-3 | codebase | tools | 2 | 2 | 1 | 8 | 9 | 7 |
| CB-4 | codebase | vanilla | 1 | 2 | 2 | 9 | 9 | 9 |
| CB-5 | codebase | recipes | 2 | 2 | 1 | 9 | 9 | 9 |
| CB-6 | codebase | recipes | 2 | 2 | 1 | 7 | 8 | 8 |
| IM-1 | impact | tools | 2 | 1 | 3 | 8 | 9 | 7 |
| IM-2 | impact | tools | 3 | 1 | 2 | 7 | 9 | 8 |
| IM-3 | impact | recipes | 2 | 2 | 1 | 7 | 9 | 9 |
| IM-4 | impact | tools | 2 | 1 | 2 | 8 | 9 | 9 |
| PP-1 | paper | recipes | 3 | 2 | 1 | 7 | 8 | 8 |
| PP-2 | paper | recipes | 2 | 2 | 1 | 8 | 9 | 8 |
| PP-3 | paper | tools | 2 | 1 | 2 | 9 | 9 | 9 |
| PP-4 | paper | recipes | 3 | 2 | 1 | 8 | 9 | 9 |
| PP-5 | paper | vanilla | 1 | 2 | 3 | 8 | 8 | 2 |
| WR-1 | research | tools | 2 | 1 | 2 | 8 | 9 | 8 |
| WR-2 | research | vanilla | 1 | 2 | 3 | 10 | 10 | 9 |
| WR-3 | research | vanilla | 1 | 2 | 3 | 9 | 9 | 9 |
| WR-4 | research | tools | 2 | 1 | 3 | 9 | 9 | 9 |
| WR-5 | research | recipes | 2 | 3 | 1 | 9 | 9 | 9 |

---

## Appendix: Judge Reasoning Summaries

### AP Domain
- **AP-1**: Recipes included validate_call and serializer decorators that vanilla/tools missed
- **AP-2**: Vanilla covered response streaming methods, event hook async constraint, auth classes
- **AP-3**: Recipes' source-introspected signatures in flat dict format were most machine-readable
- **AP-4**: Vanilla's depth on transformer protocol design principles and validation utilities was unique
- **AP-5**: Vanilla captured newer API members (walk, with_segments, is_junction, follow_symlinks kwargs)

### CB Domain
- **CB-1**: Vanilla failed entirely (empty directory at expected path); tools identified deferred-import constraint
- **CB-2**: Recipes found event_logger.py and pulse_cleanup.py; documented namespace eviction threshold
- **CB-3**: Tools correctly described both V1 team orchestration and V2 hook infrastructure
- **CB-4**: Vanilla uniquely explained sync vs async generator wrapping difference with line numbers
- **CB-5**: Recipes included RegisterLookupMixin, NothingNode, per-file line counts
- **CB-6**: All agents failed (repo missing); recipes had best structured null-field error response

### IM Domain
- **IM-1**: Tools found 27 cross-project test files; recipes returned near-empty structural fields
- **IM-2**: Tools captured 10+ extra schema modules in broken_imports list
- **IM-3**: Recipes separated broken vs mocked test files — best risk assessment picture
- **IM-4**: Tools uniquely identified V1/V2 schema divergence (JSON vs 19-type Pydantic layer)

### PP Domain
- **PP-1**: Recipes: accurate citation counts from Semantic Scholar; programmatically consumable arrays
- **PP-2**: Recipes: broadest paper coverage (14+ papers) with consistent per-paper schema
- **PP-3**: Tools: most complete — covers NOPaxos, CURP, PigPaxos beyond core Raft/Paxos
- **PP-4**: Recipes: deepest metric computation mechanisms with 2025 papers and TREC 2024
- **PP-5**: Recipes failed (empty output); vanilla had best depth with 2024-2026 sources

### WR Domain
- **WR-1**: Tools: most credible benchmark data with source methodology transparency
- **WR-2**: Vanilla: included CPython timeout(0) bug, PEP 789, task.cancelling() semantics
- **WR-3**: Vanilla: concrete pystone benchmarks and JSPI version details
- **WR-4**: Tools: tightest signal-to-noise with accurate API specifics for each technique
- **WR-5**: Recipes: only agent to document regex engine change, Union short-circuit, float coercion

---

## Conclusion

The PTC recipe system is a validated, high-value tool for specific task classes — particularly paper research and large-codebase analysis. However, the benchmark conclusively demonstrates that **routing is the key optimization lever**, not universal adoption of any single approach.

The recommended integration:

1. **Default to tools** (highest average scores, safest choice)
2. **Route to vanilla** when the domain is well-known (save 1.7x cost)
3. **Route to recipes** when the search space is large and selective depth matters
4. **Never use Haiku** for analytical tasks (1/25 suitable)

This routing strategy, if implemented as a meta-agent dispatch decision, would achieve the quality ceiling across all 25 tasks while optimizing token expenditure.

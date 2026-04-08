# PTC MCP — Persistent Tooling Containers

An MCP server that gives Claude Code sandboxed Python execution in Docker containers with persistent state, plus a composable analysis library for codebase mapping, paper research, and web extraction.

Built as a research project to answer: **can giving AI agents better tools actually save tokens and improve output quality?**

The answer turned out to be more nuanced than expected.

---

## The Problem

Claude Code agents exploring a codebase make many sequential tool calls — Glob, Read, Grep, Read, Read, Grep — each adding file contents to context. A typical exploration costs 10-15 tool calls and 8-15K context tokens, most of which is raw file content the agent reads once and summarizes.

The hypothesis: run the exploration *inside a sandbox*, return only the summary. One round-trip instead of ten. 95% less context.

## Architecture

```
Claude Code session
    │
    ├── ptc_execute(code)          ← single MCP tool call
    │       │
    │       ▼
    │   PTC Server (SSE, port 8741)
    │       │
    │       ▼
    │   Container Manager
    │       ├── Docker container pool (persistent, session-scoped)
    │       ├── Unix socket IPC (host ↔ container)
    │       └── REPL processes (persistent namespace per agent)
    │               │
    │               ▼
    │           ptc_tools library
    │               ├── repomap     (tree-sitter + PageRank)
    │               ├── symbols     (AST extraction, API diffing)
    │               ├── dependencies (call graphs, import cycles, change impact)
    │               ├── contracts   (env deps, shared state, side effects)
    │               └── research    (web search, papers, PDF, fetch pipelines)
    │
    └── result (stdout only)       ← summary returns to context
```

Key infrastructure decisions:
- **Persistent containers** with session-scoped lifecycle — variables survive across calls, no cold start after first use
- **Unix socket IPC** instead of docker exec — lower latency, structured protocol
- **Watchdog daemon** with crash recovery — server restarts reconnect to surviving containers
- **Namespace loss detection** — agent gets warned if container was reaped and state is gone

## The Evaluation

### Methodology

100 Sonnet agent dispatches across 25 analytical tasks in 5 domains:

| Domain | Tasks | Example |
|--------|-------|---------|
| API surface analysis | 5 | "Document pydantic's validation API" |
| Codebase analysis | 6 | "Map the routing architecture of this 2894-file Django project" |
| Impact analysis | 4 | "What breaks if I rename the schemas/ directory?" |
| Paper research | 5 | "Survey transformer efficiency improvements since 2023" |
| Web research | 5 | "Compare FastAPI vs Django vs Flask performance" |

Each task was run by 3 agent configurations:
- **Vanilla** — Claude's native tools only (Read, Grep, Glob, WebSearch)
- **Tools** — PTC sandbox with raw tool library (build_graph, paper_search, etc.)
- **Recipes** — PTC sandbox with 2-pass discover-then-extract patterns

All 75 outputs were evaluated by 25 independent LLM judges scoring correctness, completeness, precision, actionability, and depth (1-10 each).

Full evaluation data: [`ptc_tools/benchmarks/results/`](ptc_tools/benchmarks/results/)

### Results

#### Quality

| Agent | Correctness | Completeness | Precision | Actionability | Depth | Wins |
|-------|:-----------:|:------------:|:---------:|:-------------:|:-----:|:----:|
| tools | **8.9** | **8.4** | 7.8 | **8.3** | **8.0** | 7 |
| recipes | 8.4 | 7.9 | **7.9** | 7.8 | 7.4 | **11** |
| vanilla | 8.1 | 7.9 | 6.9 | 7.5 | 7.8 | 7 |

#### Token Efficiency (the uncomfortable finding)

| Agent | Avg Tokens | Score/1K Tokens | Tokens per Win |
|-------|:----------:|:---------------:|:--------------:|
| **vanilla** | **5,374** | **1.42** | **19,193** |
| recipes | 9,164 | 0.86 | 20,827 |
| tools | 9,580 | 0.87 | 34,214 |

**Vanilla is 1.6x more token-efficient than PTC tools.** It scores 93% as well at 56% of the cost.

Worst cases for PTC:
- WR-2 (async best practices): vanilla scored 9.4 in 2.3K tokens; tools scored 9.2 in 18.9K tokens — **8x cost for a worse answer**
- WR-3 (WASM runtimes): identical scores, tools cost 2.7x more
- AP-5 (pathlib): vanilla won on both quality and cost

The tools' *existence* changed agent behavior. When tools were available, agents explored more even when they already knew the answer.

### Key Finding: Routing, Not Tools

No single approach dominates. The task shape determines the best strategy:

```
Task arrives
    │
    ├── Model already knows the answer?        → VANILLA  (save 1.7x tokens)
    │   (well-documented APIs, stable patterns)
    │
    ├── Need precise targeted facts?           → TOOLS    (highest avg scores)
    │   (find callers, fetch benchmarks)
    │
    ├── Large search space, selection matters?  → RECIPES  (most 1st-place wins)
    │   (survey papers, navigate large codebases)
    │
    └── Uncertain?                             → TOOLS    (safest default)
```

A routing strategy that dispatches correctly wins **25/25 tasks**. Any single approach wins at most 11.

### Where PTC Genuinely Adds Value

The tools are not universally better — but for specific task shapes they provide **capabilities the model literally cannot access**:

| Task Shape | Why PTC Wins | Example |
|------------|-------------|---------|
| Large codebase navigation (>100 files) | PageRank ranks architecturally important files; agent can't read all files | CB-5: Django ORM (2894 files) |
| Paper research with citation data | Real-time arxiv/Semantic Scholar queries with citation counts | PP-1,2,4: transformer/robotics surveys |
| Impact analysis | Static dependency graph + transitive closure | IM-1,2,4: blast radius estimation |
| Code with runtime data | tree-sitter parsing, call graph construction | CB-1: deferred import detection |

Where PTC loses: well-known APIs (pathlib, httpx), stable knowledge domains (async patterns, WASM), anything the model's training data covers thoroughly.

## What's Next: Compound Queries

The evaluation revealed that PTC's token cost comes from **multiple round-trips**, not from the tools themselves. The current design:

```
Agent → ptc_execute(build_graph)  → 3K result in context
Agent → ptc_execute(rank_files)   → 2K result in context
Agent → ptc_execute(extract_syms) → 2K result in context
Total: 3 calls, ~7K context tokens
```

The redesign compresses this to:

```
Agent → ptc_execute(compound_code) → 400 token summary
Total: 1 call, ~400 context tokens
```

Same computation happens inside the container. Only the conclusion returns to context. Target: **10-20x token reduction** vs native tools for exploration tasks.

## Repository Structure

```
ptc-mcp/
├── server/                          # MCP server infrastructure
│   ├── server.py                    # FastMCP entry point (SSE transport)
│   ├── container_manager.py         # Docker lifecycle, REPL pool, IPC routing
│   ├── ipc_host.py                  # Host-side Unix socket server
│   ├── ipc_protocol.py              # Wire format (length-prefixed JSON)
│   ├── sandbox_runtime/             # Code running inside containers
│   ├── pulse_cleanup.py             # Orphaned container detection
│   ├── event_logger.py              # Structured event logging
│   ├── Dockerfile                   # Unified sandbox image
│   ├── ptc-daemon.sh                # Watchdog launcher
│   ├── tests/test_hardening.py      # Server unit tests
│   └── config.json                  # Resource limits, IPC config
│
├── ptc_tools/                       # Analysis library (runs inside containers)
│   ├── repomap.py                   # tree-sitter + PageRank codebase mapping
│   ├── symbols.py                   # Symbol extraction, API surface, diffing
│   ├── dependencies.py              # Call graphs, import cycles, change impact
│   ├── contracts.py                 # Env deps, shared state, side effects
│   ├── research/                    # Web search, papers, PDF, fetch pipelines
│   │   ├── papers.py                # arxiv + Semantic Scholar unified search
│   │   ├── search.py                # SearXNG / Tavily web search
│   │   ├── pipelines.py             # Extraction pipelines (sentences, entities)
│   │   └── ...                      # fetch, PDF, confidence, caching
│   ├── recipes/                     # 2-pass discover→extract patterns
│   ├── tests/                       # Unit tests with fixtures
│   └── benchmarks/                  # Evaluation suite
│       ├── harness.py               # Task definitions, judge builder, scoring
│       ├── agents/                  # System prompts (vanilla, tools, recipes, judge)
│       ├── tasks/                   # 25 task definitions across 5 domains
│       ├── ground_truth/            # Expected entities/facts per task
│       └── results/                 # All 100 agent outputs, judge verdicts, report
│           ├── final_report.json    # Aggregated scores, win rates, usage stats
│           ├── full_collected.json  # Raw agent outputs (1.5MB)
│           ├── per_task/            # Per-task combined outputs + verdicts
│           ├── prompts/             # All 75 agent prompts
│           └── judge_prompts/       # All 25 judge prompts
│
└── server/searxng/                  # Local search engine config
```

## Setup

```bash
# Start PTC server (requires Docker)
server/ptc-daemon.sh start

# Claude Code MCP config (one-time)
ln -s /path/to/ptc-mcp/server ~/.claude/mcp/ptc-server

# Verify
curl -s http://localhost:8741/sse --max-time 2
```

See [`server/README.md`](server/README.md) for full configuration.

## Evaluation Data

All benchmark artifacts are committed and reproducible:

| Artifact | Path | Size |
|----------|------|------|
| Full report | [`ptc_tools/benchmarks/results/report.md`](ptc_tools/benchmarks/results/report.md) | 21KB |
| Aggregated results | [`ptc_tools/benchmarks/results/final_report.json`](ptc_tools/benchmarks/results/final_report.json) | 100KB |
| Raw agent outputs | [`ptc_tools/benchmarks/results/full_collected.json`](ptc_tools/benchmarks/results/full_collected.json) | 1.5MB |
| Per-task breakdowns | [`ptc_tools/benchmarks/results/per_task/`](ptc_tools/benchmarks/results/per_task/) | 25 files |
| Agent prompts | [`ptc_tools/benchmarks/results/prompts/`](ptc_tools/benchmarks/results/prompts/) | 75 files |
| Judge prompts | [`ptc_tools/benchmarks/results/judge_prompts/`](ptc_tools/benchmarks/results/judge_prompts/) | 25 files |
| Ground truth | [`ptc_tools/benchmarks/ground_truth/`](ptc_tools/benchmarks/ground_truth/) | 25 files |
| Task definitions | [`ptc_tools/benchmarks/tasks/`](ptc_tools/benchmarks/tasks/) | 5 modules |

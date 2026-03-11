# PTC (Persistent Tooling Containers) MCP Server

An [MCP server](https://modelcontextprotocol.io/) that gives [Claude Code](https://docs.anthropic.com/en/docs/claude-code) agents sandboxed Python execution inside Docker containers.

## Why PTC?

Claude Code agents use tools like `Read`, `Grep`, and `Bash` — but every tool result flows into the conversation context. On complex tasks this means context bloat, no persistent state between calls, and no way to run computation-heavy work without consuming tokens.

PTC solves this by giving each agent a **persistent Python environment** inside a Docker container:

- **Persistent REPL per agent** — variables, imports, and data structures survive across calls. An agent can load a dataset in call 1, transform it in call 2, and query it in call 3 — without re-reading anything.
- **Filter-before-return** — agents process data *inside the container* and `print()` only the results. A 50-file scan returns 50 tokens of summary instead of 50,000 tokens of raw file contents.
- **Role-specific environments** — each role (explorer, coder, tester, researcher, auditor, strategist) gets a container with pre-installed packages tailored to its task. Explorers get `tree-sitter` and `networkx` for AST analysis; testers get `hypothesis` and `coverage`; researchers get `trafilatura` and `pypdf` for document parsing. You can add custom roles with any packages you need.
- **Multi-agent container management** — in agent teams, each teammate gets its own REPL. Sub-agents share their parent's container (no duplicate setup). Containers are reused across calls, cleaned up when idle, and orphans are automatically detected and removed between sessions.
- **Crash recovery** — REPLs are health-checked before each execution. If a REPL is unhealthy, it's automatically restarted and the agent is warned about namespace loss.

```python
# Traditional: agent reads 15 files, all contents go into context (~50K tokens)
# PTC: agent writes a script, only the summary comes back (~50 tokens)

ptc_execute(
    agent_id="analyzer",
    role="explorer",
    code="""
import ast, os, json
results = {}
for f in os.listdir('/workspace/src'):
    if f.endswith('.py'):
        tree = ast.parse(open(f'/workspace/src/{f}').read())
        classes = [n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
        if classes: results[f] = classes
print(json.dumps(results, indent=2))
"""
)
# Returns: {"models.py": ["User", "Config"], "utils.py": ["Logger"]}
```

PTC is useful for anything that benefits from computation, persistence, or specialized packages — codebase analysis, data transformation, test execution, document parsing, code generation, validation scripts, and more.

## Performance

Benchmarked across 45 codebase analysis tasks against traditional Claude Code tool usage:

| Metric | PTC | Traditional | Improvement |
|--------|-----|-------------|-------------|
| **Tasks won** | **32** | 13 | |
| Context tokens | 424,166 | 832,595 | **49% reduction** |
| Tool calls | 143 | 320 | **55% fewer** |

PTC's advantage comes from **namespace persistence** (accumulate results across calls without re-reading files) and **filter-before-return** (process data in the container, return only what matters — keeping context windows small).

PTC wins most on multi-file aggregation tasks (dataclass census, test coverage maps, codebase statistics) where traditional approaches consume large amounts of context reading files. Traditional tools win on simple single-file tasks where PTC's container startup adds overhead.

### Projected: 40/45 with a PTC Skill

Of the 13 tasks traditional won, **8 are flippable** with a skill that teaches agents how to use PTC effectively (filter-before-return, batch reads, structured output):

| Category | Tasks | Skill Fix | Flippable? |
|----------|-------|-----------|------------|
| **Token bloat** (unfiltered output) | 4, 14, 16, 18 | Skill teaches "filter in container, print() only summaries" | Yes — Task 18 had a 78x token explosion that filtering eliminates |
| **Over-iteration** (too many calls) | 15, 25 | Skill teaches "batch multiple file reads into one PTC call" | Yes — Task 15 used 10 calls vs 2 |
| **Quality gap** (accuracy/completeness) | 44, 45 | Skill teaches structured output + packages like `ast` for programmatic analysis | Yes — ablation study proved V5 beats traditional on Task 45 (0.687 vs 0.635) |
| **Container overhead** (startup cost) | 1, 3, 8, 9, 22 | Can't fix — inherent ~3s cold start per container | No — structural disadvantage on trivial tasks |

**Projected with skill: PTC 40 wins / Traditional 5 wins.** The 5 remaining losses are all trivial tasks (single-file reads, cold start measurement) where container startup overhead outweighs any benefit.

See [`benchmark/`](benchmark/) for the full methodology, scoring engine, and per-task results.

---

## How It Works

### Architecture

```
Claude Code session
  |
  |  MCP (stdio)
  v
server.py              ← FastMCP server, 5 tools exposed
  |
  v
container_manager.py   ← Routes agents to containers, manages REPL pool
  |
  |  Unix socket (NDJSON)
  v
Docker container       ← One per role, kept alive with "sleep infinity"
  |
  v
runtime.py + executor.py  ← REPL process inside container
```

**Key concepts:**

- **Container**: A long-lived Docker container for a specific role (e.g., `explorer`, `coder`). Created on first use, reused across calls. Kept alive with `sleep infinity`.
- **REPL**: A Python process inside a container, connected to the host via a Unix socket. Each agent gets its own REPL with a persistent namespace. Up to 6 REPLs per container.
- **IPC**: Host and container communicate via NDJSON over Unix domain sockets. The protocol supports `execute`, `ping/pong`, `complete`, and `error` messages.
- **Namespace persistence**: Variables assigned in one `ptc_execute` call are available in the next. The executor tracks namespace size and evicts large objects at 512MB to prevent OOM.

### Data Flow

1. Agent calls `ptc_execute(agent_id="my-agent", role="explorer", code="x = 42")`
2. Server routes to an existing container for that role, or creates a new one
3. A REPL process is started inside the container (if not already running for this agent)
4. Code is sent over the Unix socket, executed in the persistent namespace
5. `print()` output is captured and returned. Variables persist for the next call.

### MCP Tools

| Tool | Purpose |
|------|---------|
| `ptc_execute` | Execute Python code in an agent's REPL |
| `ptc_status` | Get container/REPL status (one agent or all) |
| `ptc_reset_namespace` | Clear an agent's persistent namespace |
| `ptc_shutdown` | Stop a specific agent's REPL |
| `ptc_shutdown_all` | Stop all containers |

### Resource Limits

All limits are configured in `config.json`:

| Limit | Default | Description |
|-------|---------|-------------|
| `memory_mb` | 1024 | Per-container memory limit |
| `cpu_cores` | 1 | Per-container CPU limit |
| `timeout_seconds` | 60 | Per-execution timeout |
| `max_containers` | 20 | Maximum concurrent containers |
| `max_output_bytes` | 65536 | Output truncation threshold |
| `idle_timeout_seconds` | 300 | Idle container cleanup threshold |
| `max_repls_per_container` | 6 | REPLs per container |

### Safety Features

- **Crash recovery**: Before each execution, the REPL is health-checked. If unhealthy, it's automatically restarted (namespace is lost, agent is warned).
- **Exec ID validation**: Responses are matched to requests by ID. Stale responses from timed-out calls are stored separately, not mixed with current results.
- **Pulse cleanup**: A background loop checks for orphaned containers every 10 minutes and removes them.
- **Session labeling**: Containers are tagged with the Claude Code session ID, so cleanup only affects the current session.
- **Memory eviction**: Namespace objects are evicted largest-first when total size exceeds 512MB.
- **Serialized execution**: Per-agent locking prevents concurrent executions from interleaving.

---

## Setup

### Prerequisites

- **Docker** installed and running (`docker info` should succeed)
- **Python 3.11+** on the host
- **Linux or macOS** (Unix domain sockets required — Windows is not supported)
- **Claude Code** CLI installed

### Step 1: Install host dependencies

```bash
cd ~/.claude/mcp/ptc-server
pip install -r requirements.txt
```

This installs `mcp[cli]`, the only host-side dependency.

### Step 2: Build Docker images

```bash
cd ~/.claude/mcp/ptc-server
./build-images.sh
```

This builds 7 images: 1 base + 6 role-specific. Takes ~15-20 minutes on first build. See [Docker Images](#docker-images) below for details.

Verify the build:
```bash
docker images --filter reference='ptc-*' --format 'table {{.Repository}}\t{{.Tag}}\t{{.Size}}'
```

### Step 3: Register the MCP server

```bash
claude mcp add local-ptc -- python ~/.claude/mcp/ptc-server/server.py
```

This registers PTC as a stdio MCP server. One-time operation — persists across sessions.

### Step 4: Verify

Start a new Claude Code session and call:
```
ptc_execute(agent_id="test", role="tester", code="print('hello from PTC')")
```

You should see `hello from PTC` in the response.

---

## Docker Images

PTC uses role-specific Docker images with pre-installed packages. All role images extend the base image.

### Base Image (`ptc-sandbox:latest`)

Built from `Dockerfile`. Contains only what every role needs:

- **System**: `git`
- **Python packages**: `pyyaml`, `toml`, `pytest`, `ruff`, `requests`
- **User**: Runs as non-root `ptcuser`
- **Workdir**: `/workspace` (project files mounted here)

### Role Images

Each role image adds specialized packages on top of the base:

| Role | Image | Key Packages | Use Case |
|------|-------|--------------|----------|
| `explorer` | `ptc-explorer:latest` | tree-sitter, networkx, pandas, gitpython, pydriller, jedi, radon, vulture, tiktoken | Codebase analysis, AST parsing, dependency graphs |
| `coder` | `ptc-coder:latest` | pyinstrument, pympler, radon, coverage, bandit, unidiff, tiktoken | Code writing, profiling, security scanning |
| `tester` | `ptc-tester:latest` | hypothesis, coverage, pyinstrument, big-o, memray, radon, tiktoken | Test execution, property testing, performance |
| `researcher` | `ptc-researcher:latest` | trafilatura, html2text, markdownify, readability-lxml, pypdf, pdfplumber, pandas, rapidfuzz, tiktoken | Document parsing, web scraping, text extraction |
| `auditor` | `ptc-auditor:latest` | radon, vulture, coverage, bandit, unidiff, networkx, pydriller, tiktoken, cohesion | Code quality, dead code detection, security audit |
| `strategist` | `ptc-strategist:latest` | networkx, radon, cognitive-complexity, tiktoken | Architecture analysis, complexity metrics |

### Creating Custom Role Images

To add a new role (e.g., `ml-trainer`):

1. **Create a Dockerfile** at `~/.claude/mcp/ptc-server/Dockerfile.ml-trainer`:

```dockerfile
FROM ptc-sandbox:latest
USER root
RUN pip install --no-cache-dir \
    torch torchvision scikit-learn matplotlib
USER ptcuser
```

2. **Build it**:

```bash
cd ~/.claude/mcp/ptc-server
docker build -t ptc-ml-trainer:latest -f Dockerfile.ml-trainer .
```

3. **Use it** — call `ptc_execute` with `role="ml-trainer"`:

```
ptc_execute(agent_id="trainer", role="ml-trainer", code="import torch; print(torch.__version__)")
```

The container manager automatically uses `ptc-{role}:latest` as the image name.

### Modifying Existing Role Images

To add packages to an existing role, edit its Dockerfile and rebuild:

```bash
# Edit Dockerfile.explorer to add a new package
# Then rebuild just that image:
docker build -t ptc-explorer:latest -f Dockerfile.explorer .
```

Running containers use the old image until they're stopped. Force a refresh:
```bash
# In Claude Code:
ptc_shutdown_all()
# Next ptc_execute call creates fresh containers with the new image
```

### Using Only the Base Image

If you don't need role-specific packages (e.g., agents pip install at runtime), you can skip building role images. Change `container_manager.py` line 249 from:
```python
image = f"ptc-{role}:latest"
```
to:
```python
image = docker_cfg["image"]  # uses "ptc-sandbox:latest" from config.json
```

Then only build the base: `docker build -t ptc-sandbox:latest -f Dockerfile .`

---

## Configuration

All configuration lives in `config.json`. The server reads it once at startup — changes require an MCP restart (`/mcp` in Claude Code to reconnect).

### Mount Modes

Controls what host directories are available inside containers.

**Default — project root** (recommended):
```json
"mounts": {
    "mode": "project_root",
    "custom": []
}
```
Mounts the detected git root (or cwd) to `/workspace` inside the container.

**Custom mounts**:
```json
"mounts": {
    "mode": "custom",
    "custom": [
        {"host": "/home/user/data", "container": "/data", "access": "rw"},
        {"host": "/home/user/models", "container": "/models", "access": "ro"}
    ]
}
```
`PYTHONPATH` is automatically set to include all `rw` mount paths + `/ptc_server`.

### Project Root Detection

The server detects the project root in this order:
1. `PTC_PROJECT_ROOT` environment variable (if set)
2. `git rev-parse --show-toplevel` (if in a git repo)
3. Current working directory (fallback)

---

## File Structure

```
~/.claude/mcp/ptc-server/
  server.py               # MCP server entry point (5 tools)
  container_manager.py     # Container lifecycle, REPL pool, routing
  ipc_host.py              # Host-side Unix socket server
  ipc_protocol.py          # NDJSON message types and serialization
  event_logger.py          # Structured JSONL event logging
  pulse_cleanup.py         # Orphaned container detection and cleanup
  config.json              # All configuration
  requirements.txt         # Host Python dependencies (mcp[cli])
  Dockerfile               # Base image
  Dockerfile.{role}        # Role-specific images (6 files)
  build-images.sh          # Builds all 7 images
  build-image-base.sh      # Builds base image only
  sandbox_runtime/
    runtime.py             # Container entry point, message loop
    executor.py            # Code execution engine, namespace persistence
  tests/
    test_hardening.py      # 45 tests covering all hardening fixes
    conftest.py            # Test configuration
```

## Observability

Events are logged to `~/.claude/logs/ptc-events.jsonl` in structured JSONL format. Covers container lifecycle, REPL starts/stops, code execution, and IPC health events.

To tail live events:
```bash
tail -f ~/.claude/logs/ptc-events.jsonl | python -m json.tool
```

## Troubleshooting

**"Docker required for PTC sandbox"** — Docker daemon isn't running. Start it with `sudo systemctl start docker` or equivalent.

**Container creation fails** — Check `docker images --filter reference='ptc-*'` to verify images are built. If missing, run `./build-images.sh`.

**"Container limit reached"** — 20 containers are running. Use `ptc_shutdown_all()` to clean up, or increase `max_containers` in `config.json`.

**REPL not responding** — The health check will auto-restart it on next `ptc_execute` call. You'll see a warning about namespace loss.

**Config changes not taking effect** — The server loads config once at startup. Use `/mcp` in Claude Code to reconnect, which restarts the server.

**Stale containers after session ends** — Run `python ~/.claude/mcp/ptc-server/pulse_cleanup.py --list` to see all containers, or `--dry-run` to preview cleanup.

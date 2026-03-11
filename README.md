# PTC (Persistent Tooling Containers) MCP Server

An [MCP server](https://modelcontextprotocol.io/) that gives [Claude Code](https://docs.anthropic.com/en/docs/claude-code) agents sandboxed Python execution inside Docker containers.

## Why PTC?

Claude Code agents interact with codebases through tools like `Read`, `Grep`, and `Bash`. Every tool result goes into the conversation context. This works well for small tasks, but on larger tasks two constraints emerge:

1. **No persistent state** — each tool call is independent. There's no way to accumulate results in a variable, build a data structure over multiple calls, or reuse intermediate work.
2. **Context cost** — reading files pulls their full contents into context. Scanning 20 files to extract a few fields from each means the agent pays for all 20 files worth of tokens, even though it only needs a fraction of that data.

PTC addresses both by giving each agent a persistent Python REPL inside a Docker container. Agents write code that runs in the container and return results via `print()`. Variables persist between calls.

### Persistent REPLs

Each agent gets its own REPL with a namespace that survives across `ptc_execute` calls. This enables incremental workflows:

```python
# Call 1: load and parse
ptc_execute(agent_id="a1", role="explorer", code="import ast; tree = ast.parse(open('/workspace/main.py').read())")

# Call 2: query the already-parsed tree (no re-reading)
ptc_execute(agent_id="a1", role="explorer", code="fns = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]; print(fns)")
```

The namespace is tracked for memory pressure. Objects are evicted largest-first if total size exceeds 512MB.

### Role-Specific Environments

Containers are created per role, each with pre-installed packages:

| Role | Packages | Purpose |
|------|----------|---------|
| `explorer` | tree-sitter, networkx, pandas, gitpython, jedi, radon | AST parsing, dependency graphs, code metrics |
| `coder` | pyinstrument, coverage, bandit, radon | Profiling, security scanning, complexity analysis |
| `tester` | hypothesis, coverage, memray, big-o | Property testing, coverage, memory profiling |
| `researcher` | trafilatura, pypdf, pdfplumber, pandas, rapidfuzz | Document parsing, web scraping, text extraction |
| `auditor` | radon, vulture, bandit, cohesion, networkx | Dead code detection, security audit, quality metrics |
| `strategist` | networkx, radon, cognitive-complexity | Architecture analysis, complexity metrics |

You can create custom roles with any packages — see [Creating Custom Role Images](#creating-custom-role-images).

### Multi-Agent and Sub-Agent Support

PTC is designed for multi-agent workflows:

- **Each agent gets its own REPL** — multiple agents can run concurrently in separate namespaces without interfering with each other.
- **Sub-agents share their parent's container** — when a parent agent spawns a sub-agent, the sub-agent gets a new REPL in the same container. No duplicate container creation, and packages installed by the parent are available to the sub-agent.
- **Any agent can call PTC** — the MCP server is available to the main session, teammates in agent teams, and sub-agents alike. There's no restriction on which agent type can use it.
- **Up to 6 REPLs per container** — a team of agents working on related tasks can share a single container while maintaining isolated namespaces.

### Container Lifecycle

Containers are managed automatically:

- Created on first `ptc_execute` call for a given role
- Reused across subsequent calls (no repeated startup cost after the first)
- Idle containers are cleaned up after 5 minutes with no active REPLs
- A background pulse check detects and removes orphaned containers every 10 minutes
- Containers are tagged with the Claude Code session ID, so cleanup is scoped to the current session
- REPLs are health-checked before each execution; unhealthy REPLs are restarted automatically

## Benchmark Results

Tested across 45 codebase analysis tasks, comparing PTC-based agents against agents using only standard Claude Code tools:

| Metric | PTC | Traditional |
|--------|-----|-------------|
| Tasks won | 32 | 13 |
| Context tokens | 424,166 | 832,595 |
| Tool calls | 143 | 320 |

PTC's gains come primarily from namespace persistence (no re-reading files) and filtering output in the container before returning it to context. Traditional tools win on simple single-file tasks where container startup (~3s) outweighs the benefit.

### Where Traditional Still Wins

Of the 13 tasks traditional won:

| Root Cause | Tasks | Addressable? |
|------------|-------|-------------|
| Container startup overhead on trivial tasks | 5 | No — structural cost of Docker |
| Agent returned unfiltered output (token bloat) | 4 | Yes — a usage skill fixes this |
| Agent made too many calls instead of batching | 2 | Yes — a usage skill fixes this |
| Agent missed output structure/accuracy | 2 | Yes — skill + AST packages fix this |

8 of the 13 losses trace to agent behavior, not PTC limitations. A skill that teaches filter-before-return, batch reads, and structured output patterns addresses these directly. The ablation study in `benchmark/results/` confirms this — variant V5 outperforms traditional on the hardest task (45).

See [`benchmark/`](benchmark/) for the full methodology, task definitions, scoring engine, and per-task results.

---

## Architecture

```
Claude Code session
  |
  |  MCP (stdio)
  v
server.py              ← FastMCP server, 5 tools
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

1. Agent calls `ptc_execute(agent_id, role, code)`
2. Server routes to an existing container for that role, or creates one
3. A REPL process starts inside the container (if not already running for this agent)
4. Code is sent over a Unix socket, executed in the persistent namespace
5. `print()` output is captured and returned

### MCP Tools

| Tool | Purpose |
|------|---------|
| `ptc_execute` | Execute Python code in an agent's REPL |
| `ptc_status` | Get container/REPL status (one agent or all) |
| `ptc_reset_namespace` | Clear an agent's persistent namespace |
| `ptc_shutdown` | Stop a specific agent's REPL |
| `ptc_shutdown_all` | Stop all containers |

### Resource Limits

Configured in `config.json`:

| Limit | Default |
|-------|---------|
| `memory_mb` | 1024 |
| `cpu_cores` | 1 |
| `timeout_seconds` | 60 |
| `max_containers` | 20 |
| `max_output_bytes` | 65536 |
| `idle_timeout_seconds` | 300 |
| `max_repls_per_container` | 6 |

---

## Setup

### Prerequisites

- Docker installed and running
- Python 3.11+ on the host
- Linux or macOS (Unix domain sockets — Windows not supported)
- Claude Code CLI

### Install

```bash
# 1. Clone the repo
git clone https://github.com/KartikKatam/ptc-mcp-server.git
cd ptc-mcp-server

# 2. Install host dependencies
pip install -r requirements.txt

# 3. Build Docker images (base + 6 roles, ~15 min first time)
./build-images.sh

# 4. Register with Claude Code
claude mcp add local-ptc -- python $(pwd)/server.py

# 5. Verify (in a new Claude Code session)
# ptc_execute(agent_id="test", role="tester", code="print('hello')")
```

---

## Docker Images

### Creating Custom Role Images

To add a role with specific packages:

```dockerfile
# Dockerfile.ml-trainer
FROM ptc-sandbox:latest
USER root
RUN pip install --no-cache-dir torch torchvision scikit-learn
USER ptcuser
```

```bash
docker build -t ptc-ml-trainer:latest -f Dockerfile.ml-trainer .
```

Then use `role="ml-trainer"` in `ptc_execute`. The container manager resolves `ptc-{role}:latest` automatically.

### Modifying Existing Roles

Edit the role's Dockerfile and rebuild:

```bash
docker build -t ptc-explorer:latest -f Dockerfile.explorer .
ptc_shutdown_all()  # in Claude Code, to pick up the new image
```

### Using Only the Base Image

If you prefer runtime `pip install` over pre-built role images, change `container_manager.py` line 249:

```python
# from:
image = f"ptc-{role}:latest"
# to:
image = docker_cfg["image"]  # always uses ptc-sandbox:latest
```

---

## Configuration

All configuration in `config.json`. Changes require an MCP restart (`/mcp` in Claude Code).

### Mount Modes

**Default** — mounts the detected project root to `/workspace`:
```json
"mounts": { "mode": "project_root", "custom": [] }
```

**Custom** — mount specific directories:
```json
"mounts": {
    "mode": "custom",
    "custom": [
        {"host": "/home/user/data", "container": "/data", "access": "rw"},
        {"host": "/home/user/models", "container": "/models", "access": "ro"}
    ]
}
```

### Project Root Detection

1. `PTC_PROJECT_ROOT` env var (if set)
2. `git rev-parse --show-toplevel` (if in a git repo)
3. Current working directory

---

## File Structure

```
server.py                 # MCP entry point
container_manager.py      # Container lifecycle, REPL pool
ipc_host.py               # Host-side Unix socket server
ipc_protocol.py           # NDJSON message protocol
event_logger.py           # Structured JSONL logging
pulse_cleanup.py          # Orphaned container cleanup
config.json               # Configuration
sandbox_runtime/
  runtime.py              # Container-side message loop
  executor.py             # Code execution, namespace persistence
tests/
  test_hardening.py       # 45 unit tests
benchmark/                # Benchmark suite and results
```

## Observability

Events are logged to `~/.claude/logs/ptc-events.jsonl` (JSONL). Covers container lifecycle, REPL starts/stops, code execution, and IPC health.

```bash
tail -f ~/.claude/logs/ptc-events.jsonl | python -m json.tool
```

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| "Docker required for PTC sandbox" | Docker not running | `sudo systemctl start docker` |
| Container creation fails | Images not built | `./build-images.sh` |
| "Container limit reached" | 20 containers running | `ptc_shutdown_all()` or increase `max_containers` |
| REPL not responding | Crashed REPL | Auto-restarts on next call |
| Config changes ignored | Loaded once at startup | `/mcp` in Claude Code to restart |
| Stale containers | Orphans from old sessions | `python pulse_cleanup.py --list` |

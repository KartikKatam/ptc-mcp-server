# PTC MCP — Persistent Tooling Containers

Sandboxed Python execution MCP server for Claude Code with comprehensive benchmarking.

## Structure

```
ptc-mcp/
├── server/           # MCP server implementation
│   ├── server.py     # FastMCP entry point (SSE transport)
│   ├── container_manager.py  # Docker container lifecycle + REPL pool
│   ├── ipc_host.py   # Host-side Unix socket IPC
│   ├── sandbox_runtime/      # Code that runs inside containers
│   ├── Dockerfile*   # Base + 7 role-specific images
│   ├── tests/        # Server unit tests
│   └── README.md     # Server documentation
│
└── benchmarks/
    ├── v1/           # Agent-based benchmark (45 tasks, v0-v4 iterations)
    └── v2/           # Structured benchmark suite (categories A-H, ground truth)
```

## Quick Start

See [server/README.md](server/README.md) for installation and usage.

## MCP Daemon

The server runs as a daemon managed by `server/ptc-daemon.sh`:

```bash
server/ptc-daemon.sh start   # Start daemon on port 8741
server/ptc-daemon.sh stop    # Stop daemon
server/ptc-daemon.sh status  # Check status
```

Claude Code configuration points `~/.claude/mcp/ptc-server/` at this server directory via symlink.

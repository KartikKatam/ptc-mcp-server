#!/usr/bin/env bash
# PTC MCP Server daemon — start/stop/status for shared SSE mode.
#
# The server runs inside a watchdog loop that auto-restarts on crash.
# On clean stop (via cmd_stop), a sentinel file signals the loop to exit.
#
# Usage:
#   ptc-daemon.sh start [--port 8741]
#   ptc-daemon.sh stop
#   ptc-daemon.sh status
#   ptc-daemon.sh restart [--port 8741]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PID_FILE="/tmp/ptc-server.pid"
LOG_FILE="/tmp/ptc-server.log"
STOP_SENTINEL="/tmp/ptc-server.stop"
DEFAULT_PORT=8741
MAX_RESTARTS=10
RESTART_WINDOW=60  # seconds — reset restart count after this many seconds of uptime

_is_running() {
    [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null
}

cmd_start() {
    local port="${1:-$DEFAULT_PORT}"

    if _is_running; then
        echo "PTC server already running (pid $(cat "$PID_FILE"), port $port)"
        return 0
    fi

    # Remove stale sentinel from previous stop
    rm -f "$STOP_SENTINEL"

    echo "Starting PTC server on port $port ..."

    # Launch watchdog wrapper in background
    nohup bash -c "
        restarts=0
        while true; do
            start_time=\$(date +%s)
            python3 \"$SCRIPT_DIR/server.py\" --transport sse --port $port 2>&1

            # Check if stop was requested
            if [ -f \"$STOP_SENTINEL\" ]; then
                rm -f \"$STOP_SENTINEL\"
                break
            fi

            # Calculate uptime
            end_time=\$(date +%s)
            uptime=\$(( end_time - start_time ))

            if [ \$uptime -gt $RESTART_WINDOW ]; then
                # Ran long enough — reset restart counter
                restarts=0
            fi

            restarts=\$(( restarts + 1 ))
            if [ \$restarts -gt $MAX_RESTARTS ]; then
                echo \"[watchdog] Too many restarts (\$restarts), giving up\" >&2
                break
            fi

            echo \"[watchdog] Server exited after \${uptime}s, restarting (attempt \$restarts/$MAX_RESTARTS)...\" >&2

            # Wait for port to be free (killed process may leave socket in TIME_WAIT)
            for _w in \$(seq 1 15); do
                if ! ss -tlnp 2>/dev/null | grep -q \":$port \"; then
                    break
                fi
                sleep 1
            done
            sleep 1
        done
    " > "$LOG_FILE" 2>&1 &
    local pid=$!
    echo "$pid" > "$PID_FILE"

    # Wait for server to be fully ready (HTTP health check on /health endpoint).
    # This ensures the MCP protocol stack is initialized, not just the TCP port.
    # The /health endpoint only responds after FastMCP + uvicorn are fully up.
    for i in $(seq 1 40); do
        if curl -sf "http://localhost:$port/health" >/dev/null 2>&1; then
            echo "PTC server ready (pid $pid, port $port)"
            return 0
        fi
        sleep 0.25
    done

    # Fallback: check if process is alive even if health check isn't responding
    if kill -0 "$pid" 2>/dev/null; then
        echo "WARNING: PTC server started but health check not responding (pid $pid, port $port)"
        echo "  MCP clients may fail until initialization completes. Check $LOG_FILE"
        return 0
    fi

    echo "ERROR: PTC server failed to start. Check $LOG_FILE" >&2
    cat "$LOG_FILE" >&2
    return 1
}

cmd_stop() {
    if ! _is_running; then
        echo "PTC server not running"
        rm -f "$PID_FILE" "$STOP_SENTINEL"
        return 0
    fi

    # Signal watchdog to NOT restart after server exits
    touch "$STOP_SENTINEL"

    local pid
    pid=$(cat "$PID_FILE")
    echo "Stopping PTC server (pid $pid) ..."

    # Kill the Python server first (SIGTERM triggers container cleanup).
    # Sentinel file prevents watchdog from restarting it.
    local server_pid
    server_pid=$(pgrep -f "server.py --transport sse" 2>/dev/null | head -1)

    if [ -n "$server_pid" ]; then
        kill "$server_pid" 2>/dev/null || true
        for _ in $(seq 1 20); do
            kill -0 "$server_pid" 2>/dev/null || break
            sleep 0.5
        done
        if kill -0 "$server_pid" 2>/dev/null; then
            kill -9 "$server_pid" 2>/dev/null || true
        fi
    fi

    # Kill watchdog wrapper (should already be exiting due to sentinel)
    kill "$pid" 2>/dev/null || true
    pkill -P "$pid" 2>/dev/null || true
    for _ in $(seq 1 10); do
        kill -0 "$pid" 2>/dev/null || break
        sleep 0.5
    done
    if kill -0 "$pid" 2>/dev/null; then
        kill -9 "$pid" 2>/dev/null || true
    fi

    # Final sweep: kill any orphaned server processes
    pkill -9 -f "server.py --transport sse" 2>/dev/null || true

    rm -f "$PID_FILE" "$STOP_SENTINEL"
    echo "PTC server stopped"
}

cmd_status() {
    if _is_running; then
        echo "PTC server running (pid $(cat "$PID_FILE"))"
    else
        echo "PTC server not running"
        rm -f "$PID_FILE"
        return 1
    fi
}

# --- main ---
case "${1:-}" in
    start)
        shift
        port="$DEFAULT_PORT"
        while [[ $# -gt 0 ]]; do
            case "$1" in
                --port) port="$2"; shift 2 ;;
                *) echo "Unknown arg: $1" >&2; exit 1 ;;
            esac
        done
        cmd_start "$port"
        ;;
    stop)
        cmd_stop
        ;;
    status)
        cmd_status
        ;;
    restart)
        shift
        cmd_stop
        cmd_start "${1:-$DEFAULT_PORT}"
        ;;
    *)
        echo "Usage: $0 {start|stop|status|restart} [--port PORT]" >&2
        exit 1
        ;;
esac

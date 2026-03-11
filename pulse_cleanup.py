#!/usr/bin/env python3
"""Pulse-based PTC container cleanup.

Checks active team files to determine which agents are still alive.
Containers with no active agents are stopped. Containers that are part
of active workflows (referenced in team files) are preserved.

Usage:
    # Check and clean all PTC containers for current session
    python pulse_cleanup.py

    # Only check containers for a specific session
    python pulse_cleanup.py --session abc-123

    # Dry run — show what would be cleaned
    python pulse_cleanup.py --dry-run

    # List all PTC containers with their status
    python pulse_cleanup.py --list
"""

import argparse
import json
import logging
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)


def get_ptc_containers() -> list[dict]:
    """List all running PTC containers with their labels."""
    result = subprocess.run(
        ["docker", "ps", "--filter", "name=ptc-", "--format",
         '{"name":"{{.Names}}","id":"{{.ID}}","status":"{{.Status}}","labels":"{{.Labels}}"}'],
        capture_output=True, text=True, timeout=10,
    )
    containers = []
    for line in result.stdout.strip().split("\n"):
        if line:
            try:
                containers.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return containers


def parse_container_labels(label_str: str) -> dict[str, str]:
    """Parse Docker label string 'key=val,key2=val2' into dict."""
    labels = {}
    for pair in label_str.split(","):
        if "=" in pair:
            key, val = pair.split("=", 1)
            labels[key.strip()] = val.strip()
    return labels


def get_active_agents_from_teams() -> set[str]:
    """Read all team config files and collect active agent names."""
    teams_dir = Path.home() / ".claude" / "teams"
    active_agents: set[str] = set()

    if not teams_dir.exists():
        return active_agents

    for team_dir in teams_dir.iterdir():
        if not team_dir.is_dir():
            continue
        config_file = team_dir / "config.json"
        if not config_file.exists():
            continue
        try:
            config = json.loads(config_file.read_text())
            for member in config.get("members", []):
                name = member.get("name", "")
                agent_id = member.get("agentId", "")
                if name:
                    active_agents.add(name)
                if agent_id:
                    active_agents.add(agent_id)
        except (json.JSONDecodeError, KeyError):
            pass

    return active_agents


def get_current_session_id() -> str | None:
    """Read current session ID from state file."""
    session_file = Path.home() / ".claude" / ".ptc-session-id"
    if session_file.exists():
        return session_file.read_text().strip()
    return None


def check_container_has_active_agent(
    container_name: str,
    active_agents: set[str],
) -> bool:
    """Check if any active agent is associated with this container.

    Uses docker inspect to get container labels and checks if any
    agent referenced in the labels is in the active agents set.
    Also checks if the container name contains an active agent's name pattern.
    """
    # Check via docker inspect for more detailed labels
    try:
        result = subprocess.run(
            ["docker", "inspect", "--format", "{{json .Config.Labels}}", container_name],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode == 0:
            labels = json.loads(result.stdout.strip())
            # Check if any label value matches an active agent
            for val in labels.values():
                if val in active_agents:
                    return True
    except Exception:
        pass

    # Check if container name pattern matches any active agent
    for agent in active_agents:
        if agent in container_name:
            return True

    return False


def pulse_check(
    session_id: str | None = None,
    dry_run: bool = False,
    list_only: bool = False,
) -> list[dict]:
    """Run pulse check on all PTC containers.

    Returns list of action records: {container, action, reason}
    """
    containers = get_ptc_containers()
    active_agents = get_active_agents_from_teams()

    actions = []

    for container in containers:
        name = container["name"]
        labels = parse_container_labels(container.get("labels", ""))
        container_session = labels.get("ptc.session_id", "unknown")

        # If --session specified, skip containers from other sessions
        if session_id and container_session != session_id:
            actions.append({
                "container": name,
                "session": container_session,
                "action": "skip",
                "reason": f"Different session (filtering for {session_id})",
            })
            continue

        has_active = check_container_has_active_agent(name, active_agents)

        if has_active:
            actions.append({
                "container": name,
                "session": container_session,
                "action": "keep",
                "reason": "Active agent(s) connected",
            })
        else:
            actions.append({
                "container": name,
                "session": container_session,
                "action": "stop",
                "reason": "No active agents found",
            })

            if not dry_run and not list_only:
                logger.info("Stopping orphaned container: %s", name)
                try:
                    subprocess.run(
                        ["docker", "rm", "-f", name],
                        capture_output=True, timeout=10,
                    )
                except Exception as e:
                    logger.error("Failed to stop %s: %s", name, e)

    return actions


def main() -> None:
    parser = argparse.ArgumentParser(description="PTC container pulse cleanup")
    parser.add_argument("--session", help="Only check containers for this session ID")
    parser.add_argument("--dry-run", action="store_true", help="Show what would be cleaned without acting")
    parser.add_argument("--list", action="store_true", help="List all PTC containers with status")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )

    actions = pulse_check(
        session_id=args.session,
        dry_run=args.dry_run,
        list_only=args.list,
    )

    # Print results
    if not actions:
        print("No PTC containers found.")
        return

    print(f"\n{'Container':<40} {'Session':<40} {'Action':<8} {'Reason'}")
    print("-" * 130)
    for a in actions:
        print(f"{a['container']:<40} {a['session']:<40} {a['action']:<8} {a['reason']}")

    stopped = [a for a in actions if a["action"] == "stop"]
    kept = [a for a in actions if a["action"] == "keep"]
    skipped = [a for a in actions if a["action"] == "skip"]

    print(f"\nSummary: {len(kept)} kept, {len(stopped)} {'would stop' if args.dry_run else 'stopped'}, {len(skipped)} skipped")


if __name__ == "__main__":
    main()

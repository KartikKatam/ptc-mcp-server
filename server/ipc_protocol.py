"""IPC protocol: NDJSON message types for host <-> container communication."""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

# --- Host -> Container ---


@dataclass
class ExecuteMsg:
    exec_id: str
    code: str
    type: str = "execute"


@dataclass
class PingMsg:
    type: str = "ping"


# --- Container -> Host ---


@dataclass
class CompleteMsg:
    exec_id: str
    stdout: str
    stderr: str = ""
    return_code: int = 0
    namespace_keys: list[str] = field(default_factory=list)
    namespace_size_kb: int = 0
    type: str = "complete"


@dataclass
class ErrorMsg:
    exec_id: str
    message: str
    traceback: str = ""
    type: str = "error"


@dataclass
class PongMsg:
    type: str = "pong"


# --- Serialization ---


def encode(msg: Any) -> bytes:
    """Serialize message to NDJSON line."""
    return (json.dumps(asdict(msg), separators=(",", ":")) + "\n").encode()


def decode(line: bytes) -> dict[str, Any]:
    """Deserialize NDJSON line to dict."""
    return json.loads(line.strip())


# --- ID Generation ---


def new_exec_id() -> str:
    """Generate a unique exec ID with 'e-' prefix and 12 hex chars."""
    return f"e-{uuid.uuid4().hex[:12]}"


# --- Constants ---

MAX_MESSAGE_SIZE = 1_048_576  # 1MB per message

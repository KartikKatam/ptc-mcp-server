"""Host-side IPC: Unix socket server managing one container connection."""

from __future__ import annotations

import asyncio
import logging
import os
import time
from pathlib import Path
from typing import Any

from ipc_protocol import (  # type: ignore[import-not-found]
    ExecuteMsg,
    PingMsg,
    decode,
    encode,
)

logger = logging.getLogger(__name__)


class IpcHost:
    """Host-side Unix socket server for one REPL connection.

    Manages the execute -> complete/error lifecycle.
    One IpcHost per REPL process.
    """

    def __init__(
        self,
        socket_path: str,
        event_logger: Any,
    ) -> None:
        self.socket_path = socket_path
        self._event_logger = event_logger
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._server: asyncio.Server | None = None
        self._pending_responses: dict[str, dict] = {}  # exec_id -> response

    async def start(self) -> None:
        """Create Unix socket server and start listening."""
        # Ensure parent directory exists
        Path(self.socket_path).parent.mkdir(parents=True, exist_ok=True)

        # Remove stale socket file if it exists
        if os.path.exists(self.socket_path):
            os.unlink(self.socket_path)

        self._server = await asyncio.start_unix_server(
            self._handle_client,
            path=self.socket_path,
            limit=1_048_576,  # 1MB, matches MAX_MESSAGE_SIZE from ipc_protocol
        )
        logger.info("IPC host listening on %s", self.socket_path)

    async def _handle_client(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        """Store reader/writer when container connects. Close old connection if exists."""
        if self._writer is not None:
            logger.warning("New connection replacing existing one on %s", self.socket_path)
            try:
                self._writer.close()
                await self._writer.wait_closed()
            except Exception:
                pass
        self._reader = reader
        self._writer = writer
        logger.debug("Container connected to %s", self.socket_path)

    async def send_execute(
        self,
        exec_id: str,
        code: str,
        timeout: int | float,
    ) -> dict:
        """Send code, wait for complete/error response."""
        if self._writer is None or self._reader is None:
            raise RuntimeError(
                "REPL not connected — container may have crashed or not started. "
                f"Socket: {self.socket_path}"
            )

        msg = ExecuteMsg(exec_id=exec_id, code=code)
        self._writer.write(encode(msg))
        await self._writer.drain()

        self._event_logger.log_exec_start(exec_id, exec_id, len(code), "await " in code)
        start = time.monotonic()

        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                result = {"type": "error", "exec_id": exec_id, "message": "Timeout"}
                break
            try:
                line = await asyncio.wait_for(self._reader.readline(), timeout=remaining)
                if not line:
                    result = {"type": "error", "exec_id": exec_id, "message": "Connection closed"}
                    break
                result = decode(line)
                # Check exec_id match
                response_id = result.get("exec_id")
                if response_id and response_id != exec_id:
                    # Stale/ghost response — save it, don't discard
                    logger.warning(
                        "exec_id mismatch: expected %s, got %s — storing as unclaimed",
                        exec_id, response_id,
                    )
                    self._pending_responses[response_id] = result
                    continue  # Keep reading for our response
                break  # Correct response or no exec_id (pong)
            except asyncio.TimeoutError:
                result = {"type": "error", "exec_id": exec_id, "message": "Timeout"}
                break

        duration_ms = int((time.monotonic() - start) * 1000)
        if result.get("type") == "complete":
            self._event_logger.log_exec_complete(
                exec_id, exec_id, duration_ms,
                len(result.get("stdout", "")), 0,
                result.get("namespace_keys", []),
                result.get("namespace_size_kb", 0),
            )
        else:
            self._event_logger.log_exec_error(
                exec_id, exec_id, result.get("message", "unknown"), "", duration_ms,
            )
        return result

    async def health_check(self, timeout: float = 5.0) -> bool:
        """Send ping, wait for pong. Returns True if healthy."""
        if self._writer is None or self._reader is None:
            return False

        self._writer.write(encode(PingMsg()))
        await self._writer.drain()

        try:
            line = await asyncio.wait_for(
                self._reader.readline(),
                timeout=timeout,
            )
            if not line:
                return False
            data = decode(line)
            return data.get("type") == "pong"
        except asyncio.TimeoutError:
            return False

    def get_pending_responses(self) -> dict[str, dict]:
        """Return and clear any unclaimed responses from previous timed-out calls."""
        pending = self._pending_responses.copy()
        self._pending_responses.clear()
        return pending

    async def stop(self) -> None:
        """Close connection and remove socket file."""
        self._pending_responses.clear()
        if self._writer is not None:
            self._writer.close()
            try:
                await self._writer.wait_closed()
            except Exception:
                pass

        if self._server is not None:
            self._server.close()
            try:
                await self._server.wait_closed()
            except Exception:
                pass
            self._server = None

        # Remove socket file
        try:
            if os.path.exists(self.socket_path):
                os.unlink(self.socket_path)
        except OSError:
            pass

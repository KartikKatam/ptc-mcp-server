"""Container entry point. Connects to host IPC, executes code blocks."""

from __future__ import annotations

import argparse
import asyncio
import logging
import traceback

from ipc_protocol import CompleteMsg, ErrorMsg, PongMsg, decode, encode
from sandbox_runtime.executor import Executor

logger = logging.getLogger(__name__)


def parse_args(argv: list[str] | None = None) -> str:
    """Parse CLI args, return socket_path."""
    parser = argparse.ArgumentParser(description="PTC container runtime")
    parser.add_argument("--socket", default="repl-0.sock", help="Socket filename")
    args = parser.parse_args(argv)
    return f"/ptc_ipc/{args.socket}"


async def _handle_execute(
    executor: Executor,
    exec_id: str,
    code: str,
    writer: asyncio.StreamWriter,
) -> None:
    """Run code in executor and send response back to host."""
    logger.info("executing exec_id=%s code_len=%d", exec_id, len(code))

    stdout, stderr, rc, keys, size_kb = await executor.execute(code)

    if rc == 0:
        resp = CompleteMsg(
            exec_id=exec_id,
            stdout=stdout,
            stderr=stderr,
            return_code=rc,
            namespace_keys=keys,
            namespace_size_kb=size_kb,
        )
    else:
        resp = ErrorMsg(
            exec_id=exec_id,
            message=stderr,
            traceback=stderr,
        )
    writer.write(encode(resp))
    await writer.drain()


async def run(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
) -> None:
    """Main runtime loop: read host messages, dispatch execution."""
    executor = Executor()

    logger.info("runtime loop started")

    while True:
        line = await reader.readline()
        if not line:
            logger.info("reader EOF, shutting down")
            break

        try:
            data = decode(line)
        except Exception as e:
            logger.error("Failed to decode message: %s", e)
            continue

        msg_type = data.get("type")

        try:
            if msg_type == "execute":
                exec_id = data["exec_id"]
                code = data["code"]
                await _handle_execute(executor, exec_id, code, writer)

            elif msg_type == "ping":
                writer.write(encode(PongMsg()))
                await writer.drain()
                logger.debug("pong sent")

            else:
                logger.warning("unknown message type: %s", msg_type)
        except Exception as e:
            logger.error("Error handling %s message: %s", msg_type, e)
            # Try to send error response if we have an exec_id
            if msg_type == "execute" and "exec_id" in data:
                try:
                    err_resp = ErrorMsg(
                        exec_id=data["exec_id"],
                        message=str(e),
                        traceback=traceback.format_exc(),
                    )
                    writer.write(encode(err_resp))
                    await writer.drain()
                except Exception:
                    logger.error("Failed to send error response")


async def main(argv: list[str] | None = None) -> None:
    """Entry point: parse args, connect, run loop."""
    socket_path = parse_args(argv)
    logger.info("connecting to %s", socket_path)
    reader, writer = await asyncio.open_unix_connection(socket_path)
    try:
        await run(reader, writer)
    finally:
        writer.close()
        await writer.wait_closed()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())

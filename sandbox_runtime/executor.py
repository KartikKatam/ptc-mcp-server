"""Code execution engine with persistent namespace."""

from __future__ import annotations

import importlib
import io
import logging
import sys
import textwrap
import traceback

logger = logging.getLogger(__name__)


_NAMESPACE_WARN_BYTES = 256 * 1024 * 1024  # 256MB
_NAMESPACE_EVICT_BYTES = 512 * 1024 * 1024  # 512MB
_NAMESPACE_TARGET_BYTES = 256 * 1024 * 1024  # 256MB — target after eviction


class Executor:
    """Executes Python code in a persistent namespace."""

    def __init__(self) -> None:
        self._namespace: dict = {}

    async def execute(self, code: str) -> tuple[str, str, int, list[str], int]:
        """Execute code in persistent namespace.

        Returns (stdout, stderr, return_code, namespace_keys, namespace_size_kb).
        """
        stdout_capture = io.StringIO()
        stderr_capture = io.StringIO()
        old_stdout, old_stderr = sys.stdout, sys.stderr

        try:
            sys.stdout = stdout_capture
            sys.stderr = stderr_capture

            if "await " in code:
                await self._execute_async(code)
            else:
                try:
                    compiled = compile(code, "<ptc>", "exec")
                except SyntaxError:
                    traceback.print_exc()
                    return (
                        stdout_capture.getvalue(),
                        stderr_capture.getvalue(),
                        1,
                        self._user_keys(),
                        self._namespace_size_kb(),
                    )
                exec(compiled, self._namespace)  # noqa: S102

            # If code installed packages, invalidate import caches so
            # subsequent imports find them without a REPL restart
            self._maybe_invalidate_caches(code)

            rc = 0
        except Exception:
            traceback.print_exc()
            rc = 1
        finally:
            sys.stdout = old_stdout
            sys.stderr = old_stderr

        # Check memory pressure after execution
        self._evict_if_over_limit()

        return (
            stdout_capture.getvalue(),
            stderr_capture.getvalue(),
            rc,
            self._user_keys(),
            self._namespace_size_kb(),
        )

    async def _execute_async(self, code: str) -> None:
        """Wrap code with await in async def and run in current event loop."""
        wrapped = (
            "async def _ptc_main():\n"
            + textwrap.indent(code, "    ")
            + "\n"
            + "    return {k: v for k, v in locals().items()}\n"
        )
        exec(compile(wrapped, "<ptc>", "exec"), self._namespace)  # noqa: S102
        ptc_main = self._namespace.pop("_ptc_main")
        new_locals = await ptc_main()
        self._namespace.update(new_locals)

    def _maybe_invalidate_caches(self, code: str) -> None:
        """Invalidate import caches if pip install likely happened.

        Without this, packages installed via pip in a running REPL are not
        importable because Python's import machinery caches negative lookups.
        We also clear any None entries from sys.modules (failed import attempts).
        """
        # Only check if code mentions pip or subprocess
        lower = code.lower()
        if "pip install" not in lower and "pip.main" not in lower:
            return

        logger.info("pip install detected, invalidating import caches")
        importlib.invalidate_caches()

        # Clear failed import attempts from sys.modules
        stale = [name for name, mod in sys.modules.items() if mod is None]
        for name in stale:
            del sys.modules[name]

    def _user_keys(self) -> list[str]:
        """Return namespace keys excluding builtins and internal names."""
        return [
            k for k in self._namespace if not k.startswith("_") and k != "__builtins__"
        ]

    def _namespace_size_kb(self) -> int:
        """Approximate namespace size in KB."""
        total = 0
        for k, v in self._namespace.items():
            if k == "__builtins__":
                continue
            try:
                total += sys.getsizeof(v)
            except TypeError:
                pass
        size_bytes = total
        if size_bytes > _NAMESPACE_WARN_BYTES:
            logger.warning(
                "namespace size %d MB exceeds warning threshold",
                size_bytes // (1024 * 1024),
            )
        return total // 1024

    def _evict_if_over_limit(self) -> None:
        """Evict oldest non-callable objects if namespace exceeds 512MB.

        Preserves callables (functions, classes) and evicts data objects
        from oldest to newest until size drops below 256MB target.
        """
        size_bytes = self._namespace_size_kb() * 1024
        if size_bytes < _NAMESPACE_EVICT_BYTES:
            return

        logger.warning(
            "namespace at %d MB, evicting to target %d MB",
            size_bytes // (1024 * 1024),
            _NAMESPACE_TARGET_BYTES // (1024 * 1024),
        )

        # Build list of evictable items (non-callable, non-internal)
        evictable: list[tuple[str, int]] = []
        for key in self._user_keys():
            val = self._namespace[key]
            if callable(val):
                continue
            try:
                evictable.append((key, sys.getsizeof(val)))
            except TypeError:
                pass

        # Sort by size descending — evict largest first for fastest reduction
        evictable.sort(key=lambda x: x[1], reverse=True)

        for key, obj_size in evictable:
            del self._namespace[key]
            size_bytes -= obj_size
            logger.debug("evicted %s (%d KB)", key, obj_size // 1024)
            if size_bytes < _NAMESPACE_TARGET_BYTES:
                break

        logger.info(
            "namespace after eviction: %d MB",
            (self._namespace_size_kb() * 1024) // (1024 * 1024),
        )

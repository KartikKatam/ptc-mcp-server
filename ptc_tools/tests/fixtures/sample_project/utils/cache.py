"""Caching utilities — has module-level mutable state and singleton."""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


# Module-level mutable state (for contracts tests)
_cache: dict[str, object] = {}


class CacheManager:
    """Singleton cache manager."""

    _instance: CacheManager | None = None

    def __new__(cls) -> CacheManager:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._data = {}  # type: ignore[attr-defined]
            logger.info("CacheManager initialized")
        return cls._instance

    def get(self, key: str) -> object | None:
        """Get from cache — pure read."""
        return self._data.get(key)  # type: ignore[attr-defined]

    def set(self, key: str, value: object) -> None:
        """Set in cache — impure (mutates state)."""
        self._data[key] = value  # type: ignore[attr-defined]
        _cache[key] = value

    def clear(self) -> None:
        """Clear cache — impure."""
        self._data.clear()  # type: ignore[attr-defined]
        _cache.clear()

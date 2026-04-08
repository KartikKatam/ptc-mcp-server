"""Formatting utilities — deliberately imports from cache to create a cycle.

Import graph for cycle testing:
  utils.formatting → utils.cache (direct)
  utils.cache → (no internal imports, so no real cycle here)

But we add a cross-package cycle:
  core.config → (nothing from utils)
  But utils.formatting → core.config → (module level load_config call)
"""

from __future__ import annotations

from utils.cache import CacheManager


def format_with_cache(data: list, cache_key: str) -> list:
    """Format data and cache the result."""
    cache = CacheManager()
    cached = cache.get(cache_key)
    if cached is not None:
        return cached  # type: ignore[return-value]
    result = [str(x) for x in data]
    cache.set(cache_key, result)
    return result

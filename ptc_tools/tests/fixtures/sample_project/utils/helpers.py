"""Utility functions — pure functions, no side effects."""

from __future__ import annotations


def validate_input(data: list) -> list:
    """Validate pipeline input — pure function."""
    if not isinstance(data, list):
        raise TypeError(f"Expected list, got {type(data).__name__}")
    return [x for x in data if x is not None]


def format_output(results: list) -> list:
    """Format pipeline output — pure function."""
    return [{"index": i, "value": r} for i, r in enumerate(results)]


def clamp(value: float, lo: float, hi: float) -> float:
    """Clamp value to range — pure function."""
    return max(lo, min(hi, value))

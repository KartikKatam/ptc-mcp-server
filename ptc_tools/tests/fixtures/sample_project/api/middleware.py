"""API middleware — imports from handler (creates chain: middleware → handler → pipeline)."""

from __future__ import annotations

from api.handler import handle_request


def with_auth(request_data: dict) -> dict:
    """Auth middleware — wraps handler."""
    token = request_data.get("token", "")
    if not token:
        return {"status": "error", "message": "unauthorized"}
    return handle_request(request_data)


def with_logging(request_data: dict) -> dict:
    """Logging middleware — wraps handler."""
    return handle_request(request_data)

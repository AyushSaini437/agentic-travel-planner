"""Shared helpers for all tools (the team's interface contract)."""
from typing import Any, Dict, Optional


def make_response(status: str, data: Optional[Dict[str, Any]] = None,
                  message: str = "") -> Dict[str, Any]:
    """Build the standard tool response: {status, data, message}."""
    return {"status": status, "data": data or {}, "message": message}


def success(data: Dict[str, Any], message: str = "") -> Dict[str, Any]:
    """Return a success response."""
    return make_response("success", data, message)


def error(message: str) -> Dict[str, Any]:
    """Return an error response with an empty data dict."""
    return make_response("error", {}, message)

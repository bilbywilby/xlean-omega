from __future__ import annotations
from typing import Any
from .types_defs import RequestDTO, Response

def process_request(req: RequestDTO) -> Response:
    """Pure function – no side‑effects, < 7 cyclomatic complexity."""
    if not req.get("payload"):
        return Response(status="error", error_msg="empty payload")
    # Example transformation
    result = {"echo": req["payload"]}
    return Response(status="ok", data=result)

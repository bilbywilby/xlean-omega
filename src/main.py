#!/usr/bin/env python3
"""XLean Omega CLI entry point with flexible payload parsing."""
from __future__ import annotations

import argparse
import dataclasses
import json
import signal
import sys
from typing import Any

try:
    from .core_logic import process_request
    from .types_defs import RequestDTO
except ImportError:
    from src.core_logic import process_request
    from src.types_defs import RequestDTO


def _handle_sigint(signum: int, frame: Any) -> None:
    print("\n🦆 Graceful shutdown…")
    sys.exit(0)


def _parse_payload(raw: str) -> dict[str, Any]:
    stripped = raw.strip()
    if stripped.startswith("{"):
        parsed = json.loads(stripped)
        if isinstance(parsed, dict):
            return parsed
    return {"msg": raw}


def _to_json_ready(resp: Any) -> Any:
    if dataclasses.is_dataclass(resp) and not isinstance(resp, type):
        return dataclasses.asdict(resp)
    if isinstance(resp, dict):
        return resp
    if hasattr(resp, "__dict__"):
        return vars(resp)
    return str(resp)


def build_cli() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="XLean Omega CLI entry point (accepts plain text or JSON object payloads)"
    )
    parser.add_argument(
        "--payload",
        type=str,
        required=True,
        help="Plain string message or JSON object string payload",
    )
    parser.add_argument(
        "--user-id",
        type=str,
        default="cli",
        help="Optional caller identifier (default: cli)",
    )
    parser.add_argument(
        "--pretty",
        action="store_true",
        help="Pretty-print JSON response output",
    )
    return parser


def main() -> None:
    signal.signal(signal.SIGINT, _handle_sigint)
    args = build_cli().parse_args()
    payload_obj = _parse_payload(args.payload)
    req: RequestDTO = {"user_id": args.user_id, "payload": payload_obj}
    resp = process_request(req)
    if args.pretty:
        print(json.dumps(_to_json_ready(resp), indent=2, sort_keys=True))
    else:
        print(resp)


if __name__ == "__main__":
    main()

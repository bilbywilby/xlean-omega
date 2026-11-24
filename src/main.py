#!/usr/bin/env python3
import argparse
import signal
import sys
from pathlib import Path
from .core_logic import process_request
from .types_defs import RequestDTO

def _handle_sigint(signum, frame):
    print("\n🦆 Graceful shutdown…")
    sys.exit(0)

def build_cli() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="XLean Omega entry point")
    p.add_argument("--payload", type=str, required=True, help="JSON string payload")
    return p

def main() -> None:
    signal.signal(signal.SIGINT, _handle_sigint)
    args = build_cli().parse_args()
    # Minimal validation – real‑world would use pydantic / jsonschema
    req: RequestDTO = {"user_id": "cli", "payload": {"msg": args.payload}}
    resp = process_request(req)
    print(resp)

if __name__ == "__main__":
    main()

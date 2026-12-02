#!/usr/bin/env python3
import argparse
import hmac
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def _token() -> str:
    env_tok = os.environ.get("MASTER_DASHBOARD_TOKEN", "").strip()
    if env_tok:
        return env_tok
    for candidate in (
        Path.home() / ".secrets/master_dashboard_token",
        Path.home() / ".config/tmu/dashboard.token",
    ):
        if candidate.is_file():
            val = candidate.read_text(encoding="utf-8").strip()
            if val:
                return val
    return ""


def _base_url(host: str, port: int) -> str:
    return f"http://{host}:{port}"


def _request(
    url: str,
    token: str,
    method: str = "GET",
    payload: dict | None = None,
    timeout: float = 5.0,
) -> tuple[int, str]:
    headers = {"Accept": "application/json, text/event-stream, text/plain"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")
    except urllib.error.URLError as exc:
        return 0, json.dumps({"error": str(exc.reason)})


def _print_body(body: str, raw: bool) -> None:
    if raw:
        print(body)
        return
    try:
        print(json.dumps(json.loads(body), indent=2))
    except json.JSONDecodeError:
        lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
        print("\n".join(lines[:40]))


def _extract_log_lines(body: str) -> list[str]:
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        out: list[str] = []
        for raw_line in body.splitlines():
            line = raw_line.strip()
            if not line or line.startswith(":"):
                continue
            if line.startswith("data:"):
                line = line[5:].strip()
            if line:
                out.append(line)
        return out

    if isinstance(parsed, dict):
        for key in ("lines", "logs", "entries", "output"):
            val = parsed.get(key)
            if isinstance(val, list):
                return [str(item) for item in val]
            if isinstance(val, str) and val:
                return val.splitlines()
        return [json.dumps(parsed)]
    if isinstance(parsed, list):
        return [str(item) for item in parsed]
    return [str(parsed)]


def cmd_status(args: argparse.Namespace) -> int:
    tok = _token()
    base = _base_url(args.host, args.port)
    for path in ("/api/health", "/health", "/api/status", "/api/dags", "/"):
        code, body = _request(f"{base}{path}", tok, "GET")
        if code not in (0, 404):
            print(f"[{code}] {path}")
            _print_body(body, args.raw)
            return 0 if 200 <= code < 300 else 1
    print("[0] Connection failed", file=sys.stderr)
    return 2


def cmd_dags(args: argparse.Namespace) -> int:
    tok = _token()
    if not tok:
        print("MASTER_DASHBOARD_TOKEN is unset", file=sys.stderr)
        return 2
    code, body = _request(f"{_base_url(args.host, args.port)}/api/dags", tok, "GET")
    print(f"[{code}] GET /api/dags")
    _print_body(body, args.raw)
    return 0 if 200 <= code < 300 else 1


def cmd_run(args: argparse.Namespace) -> int:
    tok = _token()
    if not tok:
        print("MASTER_DASHBOARD_TOKEN is unset", file=sys.stderr)
        return 2
    payload: dict = {"dag": args.dag, "name": args.dag}
    if args.params:
        try:
            payload["params"] = json.loads(args.params)
        except json.JSONDecodeError as exc:
            print(f"Invalid --params JSON: {exc}", file=sys.stderr)
            return 2

    base = _base_url(args.host, args.port)
    endpoints = [args.endpoint] if args.endpoint else [
        f"/api/dags/{urllib.parse.quote(args.dag)}/run",
        "/api/run",
        "/api/action",
    ]
    if args.endpoint == "/api/action":
        payload["action"] = "run_dag"

    for ep in endpoints:
        code, body = _request(f"{base}{ep}", tok, "POST", payload)
        if code != 404 or args.endpoint:
            print(f"[{code}] POST {ep}")
            _print_body(body, args.raw)
            return 0 if 200 <= code < 300 else 1
    print("[404] No matching DAG execution endpoint found", file=sys.stderr)
    return 1


def _fetch_logs_once(base: str, tok: str, args: argparse.Namespace) -> tuple[int, str, str]:
    query: dict[str, str] = {}
    if args.dag:
        query["dag"] = args.dag
    if args.run_id:
        query["run_id"] = args.run_id
    if args.lines > 0:
        query["lines"] = str(args.lines)
    qs = f"?{urllib.parse.urlencode(query)}" if query else ""

    candidates = [args.endpoint] if args.endpoint else [
        f"/api/logs{qs}",
        f"/api/runs/{urllib.parse.quote(args.run_id)}/logs" if args.run_id else "",
        f"/api/dags/{urllib.parse.quote(args.dag)}/logs{qs}" if args.dag else "",
        f"/api/stream{qs}",
    ]
    for path in [c for c in candidates if c]:
        code, body = _request(f"{base}{path}", tok, "GET")
        if code != 404 or args.endpoint:
            return code, path, body
    return 404, "/api/logs", json.dumps({"error": "No log endpoint found"})


def cmd_logs(args: argparse.Namespace) -> int:
    tok = _token()
    if not tok:
        print("MASTER_DASHBOARD_TOKEN is unset", file=sys.stderr)
        return 2
    base = _base_url(args.host, args.port)
    seen: list[str] = []

    try:
        while True:
            code, path, body = _fetch_logs_once(base, tok, args)
            if code == 0:
                print("[0] Connection failed", file=sys.stderr)
                return 2
            if not (200 <= code < 300):
                print(f"[{code}] GET {path}")
                _print_body(body, args.raw)
                return 1

            if args.raw and not args.follow:
                print(body)
                return 0

            lines = _extract_log_lines(body)
            if args.lines > 0 and not seen:
                lines = lines[-args.lines:]

            if not args.follow:
                print("\n".join(lines))
                return 0

            if lines == seen[: len(lines)] and len(lines) >= len(seen):
                new_lines = lines[len(seen):]
            else:
                new_lines = lines[len(seen):] if len(lines) > len(seen) else lines
            for line in new_lines:
                print(line, flush=True)
            seen = lines
            time.sleep(max(0.2, args.interval))
    except KeyboardInterrupt:
        return 0


def cmd_action(args: argparse.Namespace) -> int:
    tok = _token()
    if not tok:
        print("MASTER_DASHBOARD_TOKEN is unset", file=sys.stderr)
        return 2
    payload: dict = {}
    if args.action:
        payload["action"] = args.action
    if args.params:
        payload["params"] = json.loads(args.params)
    body_arg = payload if (args.method.upper() != "GET" or payload) else None
    code, body = _request(
        f"{_base_url(args.host, args.port)}{args.endpoint}",
        tok,
        args.method.upper(),
        body_arg,
    )
    print(f"[{code}] {args.method.upper()} {args.endpoint}")
    _print_body(body, args.raw)
    return 0 if 200 <= code < 300 else 1


def cmd_check_token(args: argparse.Namespace) -> int:
    expected = _token()
    provided = args.candidate if args.candidate is not None else expected
    ok = bool(expected) and hmac.compare_digest(expected, provided)
    print(json.dumps({"token_present": bool(expected), "match": ok}))
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="tmu_cui.py", description="CUI client for termux-master-ultra")
    p.add_argument("--host", default=os.environ.get("DASHBOARD_HOST", "127.0.0.1"))
    p.add_argument("--port", type=int, default=int(os.environ.get("DASHBOARD_PORT", "5000")))
    p.add_argument("--raw", action="store_true")
    sub = p.add_subparsers(dest="command", required=True)

    s_status = sub.add_parser("status", help="Query dashboard status/health")
    s_status.set_defaults(func=cmd_status)

    s_dags = sub.add_parser("dags", help="List available DAGs")
    s_dags.set_defaults(func=cmd_dags)

    s_run = sub.add_parser("run", help="Trigger execution of a named DAG")
    s_run.add_argument("dag", help="DAG name or identifier")
    s_run.add_argument("--params", default="", help="JSON string of execution parameters")
    s_run.add_argument("--endpoint", default="", help="Override target POST endpoint")
    s_run.set_defaults(func=cmd_run)

    s_logs = sub.add_parser("logs", help="Fetch or tail dashboard/DAG logs")
    s_logs.add_argument("--dag", default="", help="Filter logs by DAG name")
    s_logs.add_argument("--run-id", default="", help="Filter logs by run ID")
    s_logs.add_argument("--lines", type=int, default=50, help="Number of tail lines to display")
    s_logs.add_argument("--follow", "-f", action="store_true", help="Poll for new log lines until Ctrl+C")
    s_logs.add_argument("--interval", type=float, default=1.0, help="Follow poll interval in seconds")
    s_logs.add_argument("--endpoint", default="", help="Override target GET log endpoint")
    s_logs.set_defaults(func=cmd_logs)

    s_act = sub.add_parser("action", help="Send authenticated request to dashboard")
    s_act.add_argument("action", nargs="?", default="", help="Optional action name")
    s_act.add_argument("--endpoint", default="/api/action")
    s_act.add_argument("--method", default="POST")
    s_act.add_argument("--params", default="")
    s_act.set_defaults(func=cmd_action)

    s_tok = sub.add_parser("check-token", help="Validate MASTER_DASHBOARD_TOKEN presence and match")
    s_tok.add_argument("--candidate", default=None)
    s_tok.set_defaults(func=cmd_check_token)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

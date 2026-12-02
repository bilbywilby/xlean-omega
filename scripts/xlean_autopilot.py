#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


def _resolve_repo(target: str | None) -> Path:
    candidates: list[Path] = []
    if target:
        p = Path(target).expanduser()
        alias_map = {
            "xlean": Path.home() / "projects/xlean-omega",
            "xlean-omega": Path.home() / "projects/xlean-omega",
        }
        if target in alias_map:
            candidates.append(alias_map[target])
        candidates.extend([
            p,
            p / "xlean-omega",
            Path.home() / "projects" / p.name,
            Path.home() / "projects" / f"{p.name}-omega",
        ])
    else:
        candidates.extend([
            Path.cwd(),
            Path.home() / "projects/xlean-omega",
            Path.home() / "xlean-omega",
        ])

    for cand in candidates:
        resolved = cand.resolve()
        if (resolved / "Makefile").is_file() or (resolved / ".git").exists():
            return resolved
    raise FileNotFoundError(f"Could not locate xlean repository from: {target or 'cwd/defaults'}")


def _ensure_token(env: dict[str, str]) -> str:
    tok = env.get("MASTER_DASHBOARD_TOKEN", "").strip()
    if tok:
        return tok

    secret_files = (
        Path.home() / ".secrets/master_dashboard_token",
        Path.home() / ".config/tmu/dashboard.token",
    )
    for sf in secret_files:
        if sf.is_file():
            val = sf.read_text(encoding="utf-8").strip()
            if val:
                env["MASTER_DASHBOARD_TOKEN"] = val
                return val

    generated = secrets.token_urlsafe(24)
    secret_files[0].parent.mkdir(parents=True, exist_ok=True)
    secret_files[0].parent.chmod(0o700)
    secret_files[0].write_text(generated + "\n", encoding="utf-8")
    secret_files[0].chmod(0o600)
    env["MASTER_DASHBOARD_TOKEN"] = generated
    return generated


def _health_ok(host: str, port: int, token: str) -> bool:
    for path in ("/api/health", "/health", "/api/dags"):
        url = f"http://{host}:{port}{path}"
        headers = {"Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                if 200 <= resp.status < 300:
                    return True
        except (urllib.error.URLError, TimeoutError, OSError):
            continue
    return False


def _start_dashboard_if_needed(repo: Path, env: dict[str, str], host: str, port: int) -> subprocess.Popen | None:
    dash = repo / "lib/ultra/dashboard.py"
    token = env.get("MASTER_DASHBOARD_TOKEN", "")
    if not dash.is_file() or _health_ok(host, port, token):
        return None

    log_path = Path.home() / ".tmp/xlean_autopilot_dash.log"
    log_file = log_path.open("w", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, str(dash)],
        cwd=str(repo),
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        if _health_ok(host, port, token):
            return proc
        time.sleep(0.2)
    return proc


def _run_cmd(cmd: list[str], cwd: Path, env: dict[str, str]) -> int:
    proc = subprocess.run(cmd, cwd=str(cwd), env=env)
    return proc.returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="xlean_autopilot.py",
        description="Autonomous build, verification, and sync runner for xlean-omega.",
    )
    parser.add_argument(
        "repo",
        nargs="?",
        default=None,
        help="Path or shorthand pointing to xlean / xlean-omega",
    )
    parser.add_argument("--host", default=os.environ.get("DASHBOARD_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("DASHBOARD_PORT", "5000")))
    parser.add_argument("--skip-server", action="store_true", help="Do not start dashboard.py during verification")
    parser.add_argument("--commit-msg", default="", help="Commit message when --push is used")
    parser.add_argument("--push", action="store_true", help="Stage, commit, and push changes after verification passes")
    args = parser.parse_args(argv)

    repo = _resolve_repo(args.repo)
    env = os.environ.copy()
    token = _ensure_token(env)
    env.setdefault("TMPDIR", str(Path.home() / ".tmp"))
    Path(env["TMPDIR"]).mkdir(parents=True, exist_ok=True)

    server_proc: subprocess.Popen | None = None
    try:
        if not args.skip_server:
            server_proc = _start_dashboard_if_needed(repo, env, args.host, args.port)

        cui = repo / "lib/ultra/tmu_cui.py"
        if cui.is_file():
            rc = _run_cmd([sys.executable, str(cui), "check-token"], repo, env)
            if rc != 0:
                return rc

        rc = _run_cmd(["make", "verify-cui"], repo, env)
        if rc != 0:
            return rc

        if args.push:
            status = subprocess.check_output(["git", "status", "--porcelain"], cwd=str(repo), text=True).strip()
            if status:
                msg = args.commit_msg.strip() or "Autonomous xlean verification and manifest sync"
                if _run_cmd(["git", "add", "-A"], repo, env) != 0:
                    return 1
                if _run_cmd(["git", "commit", "-m", msg], repo, env) != 0:
                    return 1
                if _run_cmd(["git", "push", "origin", "HEAD"], repo, env) != 0:
                    return 1
    finally:
        if server_proc is not None:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                server_proc.kill()

    print(json.dumps({"repo": str(repo), "token_configured": bool(token), "status": "ok"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

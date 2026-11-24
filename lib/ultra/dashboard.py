from __future__ import annotations

import hmac
import os
import subprocess
import sys
from pathlib import Path

from flask import Flask, abort, jsonify, render_template_string, request

app = Flask("termux-master-ultra")

MASTER_STORAGE = Path(os.environ.get("MASTER_STORAGE", Path.home() / ".termux_master"))
DAGS_DIR = MASTER_STORAGE / "dags"
LOGS_DIR = MASTER_STORAGE / "logs"
LOCKS_DIR = MASTER_STORAGE / "locks"
DASHBOARD_TOKEN = os.environ.get("MASTER_DASHBOARD_TOKEN", "")


def _ensure_dirs() -> None:
    for d in (DAGS_DIR, LOGS_DIR, LOCKS_DIR):
        d.mkdir(parents=True, exist_ok=True)


@app.before_request
def verify_auth() -> None:
    """Bearer-token-only auth. No query-string or form fallback."""
    if not DASHBOARD_TOKEN:
        return  # loopback-only development mode (enforced at startup)

    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        abort(401, description="Missing or invalid Authorization header")

    token = auth_header.removeprefix("Bearer ").strip()
    if not hmac.compare_digest(token.encode(), DASHBOARD_TOKEN.encode()):
        abort(401, description="Invalid authentication token")


@app.route("/")
def index():
    return render_template_string(
        """
<!DOCTYPE html>
<html>
<head><title>Termux Master Ultra HUD</title></head>
<body style="font-family: monospace; background: #121212; color: #00ff00; padding: 20px;">
<h2>Termux Master Ultra HUD</h2>
<p>Status: <span style="color: #00ffaa;">ONLINE</span></p>
<hr>
<h3>Available DAGs</h3>
<ul id="dag-list">Loading...</ul>
<script>
    var TOKEN = sessionStorage.getItem('dash_token') || prompt('Dashboard token:') || '';
    sessionStorage.setItem('dash_token', TOKEN);
    function hdrs() {
        return {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + TOKEN};
    }
    fetch('/api/dags', {headers: hdrs()})
        .then(function (r) {
            if (r.status === 401) { sessionStorage.clear(); location.reload(); return null; }
            return r.json();
        })
        .then(function (data) {
            if (!data) return;
            document.getElementById('dag-list').innerHTML = data.dags.map(function (d) {
                var esc = d.replace(/&/g, '&amp;').replace(/</g, '&lt;')
                           .replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
                return '<li>' + esc +
                       ' <button onclick="runDag(\\'' + esc.replace(/&#39;/g, "\\'") + '\\')">Run</button></li>';
            }).join('');
        });
    function runDag(name) {
        fetch('/api/run', {method: 'POST', headers: hdrs(), body: JSON.stringify({dag: name})})
            .then(function (r) { return r.json(); })
            .then(function (res) { alert(JSON.stringify(res)); });
    }
</script>
</body>
</html>
"""
    )


@app.route("/api/dags", methods=["GET"])
def list_dags():
    _ensure_dirs()
    dags = sorted(p.name for p in DAGS_DIR.glob("*.py") if p.is_file())
    return jsonify({"dags": dags})


def _lock_is_live(stem: str) -> bool:
    """True if an existing lock belongs to a still-running process."""
    p = LOCKS_DIR / f"{stem}.lock"
    if not p.exists():
        return False
    pid = p.read_text().strip()
    if pid.isdigit() and Path("/proc", pid).exists():
        return True
    p.unlink(missing_ok=True)  # stale lock from a dead process
    return False


@app.route("/api/run", methods=["POST"])
def run_dag():
    _ensure_dirs()
    data = request.get_json(silent=True) or {}
    dag_name = data.get("dag")

    if not isinstance(dag_name, str) or not dag_name or "/" in dag_name or "\\" in dag_name or ".." in dag_name:
        abort(400, description="Invalid DAG name")

    safe_dag_path = (DAGS_DIR / dag_name).resolve()
    if (
        safe_dag_path.suffix != ".py"
        or not safe_dag_path.is_relative_to(DAGS_DIR.resolve())
        or not safe_dag_path.is_file()
    ):
        abort(404, description="DAG not found or invalid path")

    stem = safe_dag_path.stem
    if _lock_is_live(stem):
        abort(409, description="DAG is already running")

    try:
        fd = os.open(LOCKS_DIR / f"{stem}.lock", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        abort(409, description="DAG is already running")

    log_file = LOGS_DIR / f"{stem}.log"
    try:
        with open(log_file, "a") as lf:
            proc = subprocess.Popen(
                ["python3", str(safe_dag_path)],
                stdout=lf,
                stderr=subprocess.STDOUT,
                shell=False,
            )
        os.write(fd, str(proc.pid).encode())
    except Exception:
        (LOCKS_DIR / f"{stem}.lock").unlink(missing_ok=True)
        app.logger.exception("Failed to start DAG %s", stem)
        abort(500, description="Failed to start DAG")
    finally:
        os.close(fd)

    return jsonify({"status": "started", "pid": proc.pid, "dag": safe_dag_path.name})


if __name__ == "__main__":
    _ensure_dirs()
    default_host = "0.0.0.0" if DASHBOARD_TOKEN else "127.0.0.1"
    host = os.environ.get("MASTER_DASHBOARD_HOST", default_host)
    if not DASHBOARD_TOKEN and host not in ("127.0.0.1", "localhost"):
        sys.exit("Refusing to bind non-loopback without MASTER_DASHBOARD_TOKEN set.")
    port = int(os.environ.get("MASTER_DASHBOARD_PORT", "5000"))
    app.run(host=host, port=port, debug=False)

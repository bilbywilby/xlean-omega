from __future__ import annotations

import hmac
import os
import subprocess
import sys
from pathlib import Path

from flask import Flask, abort, jsonify, render_template_string, request

app = Flask("termux-master-ultra")

MASTER_STORAGE = Path(os.environ.get("MASTER_STORAGE", "~/.termux_master")).expanduser()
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
    active_token = _tmu_expected_token() or DASHBOARD_TOKEN
    if not active_token:
        return  # loopback-only development mode (enforced at startup)

    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        abort(401, description="Missing or invalid Authorization header")

    token = auth_header.removeprefix("Bearer ").strip()
    if not hmac.compare_digest(token.encode(), active_token.encode()):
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


@app.route("/api/health", methods=["GET"])
def health_check():
    _sc_guard_call("health_check")
    writable = True
    try:
        _ensure_dirs()
    except OSError:
        writable = False
    return jsonify(
        {
            "status": "ok" if writable else "degraded",
            "storage": str(MASTER_STORAGE),
            "writable": writable,
        }
    )


@app.route("/api/dags", methods=["GET"])
def list_dags():
    _sc_guard_call('list_dags')
    _ensure_dirs()
    dags = sorted(p.name for p in DAGS_DIR.glob("*.py") if p.is_file())
    return jsonify({"dags": dags})


def _lock_is_live(stem: str) -> bool:
    _sc_guard_call('_lock_is_live')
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
    _sc_guard_call('run_dag')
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


# --- TMU CSRF (tmu_patch_csrf.py) -----------------------------------
import hashlib as _hl
import hmac as _hm
import os as _os
import secrets as _sc
import time as _tm
from flask import jsonify as _jsonify, request as _req

# per-process secret by default (restart = old tokens die); never derived
# from the auth token
_CSRF_KEY = (_os.environ.get("TM_CSRF_SECRET") or "").encode() or _sc.token_bytes(32)
_CSRF_COOKIE = "tm_csrf"
_CSRF_TTL = int(_os.environ.get("TM_CSRF_TTL", "43200"))


def _csrf_issue():
    body = "%d.%s" % (int(_tm.time()), _sc.token_hex(16))
    return body + "." + _hm.new(_CSRF_KEY, body.encode(), _hl.sha256).hexdigest()


def _csrf_ok(tok):
    try:
        ts, nonce, sig = tok.split(".")
        good = _hm.new(_CSRF_KEY, ("%s.%s" % (ts, nonce)).encode(), _hl.sha256).hexdigest()
        return _hm.compare_digest(sig, good) and 0 <= _tm.time() - int(ts) <= _CSRF_TTL
    except (AttributeError, ValueError, TypeError):
        return False


def _csrf_cookie(resp, tok):
    resp.set_cookie(_CSRF_COOKIE, tok, samesite="Strict", httponly=True, secure=_req.is_secure)


@app.before_request
def _csrf_guard():
    if _req.method in ("GET", "HEAD", "OPTIONS"):
        return None
    active_token = (
        _tmu_expected_token() if "_tmu_expected_token" in globals() else ""
    ) or DASHBOARD_TOKEN
    auth_header = _req.headers.get("Authorization", "")
    if active_token and auth_header.startswith("Bearer "):
        token = auth_header.removeprefix("Bearer ").strip()
        if _hm.compare_digest(token.encode(), active_token.encode()):
            return None
    sent = _req.headers.get("X-CSRF-Token", "")
    ck = _req.cookies.get(_CSRF_COOKIE, "")
    if not sent or not _hm.compare_digest(sent.encode(), ck.encode()) or not _csrf_ok(sent):
        return _jsonify({"error": "csrf"}), 403
    return None


@app.route("/api/csrf-token")
def _csrf_token_ep():
    tok = _csrf_issue()
    resp = _jsonify({"token": tok})
    resp.headers["Cache-Control"] = "no-store"
    _csrf_cookie(resp, tok)
    return resp


_CSRF_JS = ('<script>(function(){var t=__T__,f=window.fetch;'
            'function go(u,o,r){o=o||{};var m=(o.method||"GET").toUpperCase();'
            'if(m==="GET"||m==="HEAD")return f(u,o);'
            'var h=new Headers(o.headers||{});h.set("X-CSRF-Token",t);o.headers=h;'
            'return f(u,o).then(function(x){if(x.status!==403||r)return x;'
            'return f("/api/csrf-token").then(function(y){return y.json()})'
            '.then(function(j){t=j.token;return go(u,o,1)})})}'
            'window.fetch=function(u,o){return go(u,o,0)}})();</script>')


@app.after_request
def _csrf_inject(resp):
    if resp.mimetype == "text/html" and resp.status_code == 200 and not resp.direct_passthrough:
        tok = _csrf_issue()
        html = resp.get_data(as_text=True)
        js = _CSRF_JS.replace("__T__", '"%s"' % tok)
        i = html.lower().rfind("</body>")
        resp.set_data(html[:i] + js + html[i:] if i >= 0 else html + js)
        _csrf_cookie(resp, tok)
    return resp
# --- /TMU CSRF -------------------------------------------------------


# --- TMU LOG+BIND (tmu_patch_logbind.py) ---
import logging as _lb_lg
import os as _lb_os
import re as _lb_re
from logging.handlers import RotatingFileHandler as _lb_RFH


class _LbPrivRFH(_lb_RFH):
    """RotatingFileHandler whose files are created 0600."""

    def _open(self):
        old = _lb_os.umask(0o077)
        try:
            return super()._open()
        finally:
            _lb_os.umask(old)


class _LbFmt(_lb_lg.Formatter):
    """Strips ANSI colour codes (werkzeug adds them) so the HUD shows clean text."""

    def format(self, record):
        return _lb_re.sub(r"\x1b\[[0-9;]*m", "", super().format(record))


def _lb_setup_logging():
    base = _lb_os.environ.get("MASTER_STORAGE") or _lb_os.path.expanduser("~/.termux_master")
    d = _lb_os.environ.get("MASTER_LOG_DIR") or _lb_os.path.join(base, "logs")
    try:
        _lb_os.makedirs(d, mode=0o700, exist_ok=True)
        h = _LbPrivRFH(_lb_os.path.join(d, "dashboard.log"), encoding="utf-8",
                       maxBytes=int(_lb_os.environ.get("TM_LOG_MAX_BYTES", "1048576")),
                       backupCount=int(_lb_os.environ.get("TM_LOG_BACKUPS", "3")))
    except (OSError, ValueError) as e:
        app.logger.warning("file logging disabled: %s", e)
        return
    h.setFormatter(_LbFmt("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    lvl = getattr(_lb_lg, _lb_os.environ.get("TM_LOG_LEVEL", "INFO").upper(), _lb_lg.INFO)
    for name in (app.logger.name, "werkzeug"):
        lg = _lb_lg.getLogger(name)
        if not any(isinstance(x, _lb_RFH) for x in lg.handlers):
            lg.addHandler(h)
        lg.setLevel(lvl)


_lb_setup_logging()


import argparse as _lb_ap
import os as _lb_os2
import sys as _lb_sys

_LB_TOKEN_VARS = ('MASTER_DASHBOARD_TOKEN',)


def _lb_bind():
    ap = _lb_ap.ArgumentParser(add_help=False)
    ap.add_argument("--host", default=_lb_os2.environ.get("MASTER_DASH_HOST"))
    envp = int(_lb_os2.environ.get("MASTER_DASH_PORT") or 0) or None
    ap.add_argument("--port", type=int, default=envp)
    ns, rest = ap.parse_known_args(_lb_sys.argv[1:])
    _lb_sys.argv[1:] = rest
    if ns.host and ns.host not in ("127.0.0.1", "localhost", "::1"):
        has_tok = any(_lb_os2.environ.get(v) for v in _LB_TOKEN_VARS)
        if not has_tok and _lb_os2.environ.get("TM_ALLOW_OPEN_BIND") != "1":
            print("refusing to bind %s without a token (%s); set it or TM_ALLOW_OPEN_BIND=1"
                  % (ns.host, "/".join(_LB_TOKEN_VARS) or "no token var found in source"),
                  file=_lb_sys.stderr)
            _lb_sys.exit(2)
    orig = app.run

    def run(*a, **k):
        k = dict(zip(("host", "port", "debug", "load_dotenv"), a), **k)
        if ns.host:
            k["host"] = ns.host
        if ns.port:
            k["port"] = ns.port
        return orig(**k)

    app.run = run


if __name__ == "__main__":
    _lb_bind()
# --- /TMU LOG+BIND ---


# --- TMU SINK CONTAINMENT ---
import os as _sc_os
from pathlib import Path as _sc_Path


def _sc_confined_path(root_dir, name, basename_only=False):
    if not name or name in (".", ".."):
        return None
    if basename_only and _sc_os.path.basename(name) != name:
        return None
    base = _sc_Path(root_dir).expanduser().resolve()
    raw = _sc_Path(name).expanduser()
    cand = raw.resolve() if raw.is_absolute() else (base / raw).resolve()
    try:
        cand.relative_to(base)
        return cand
    except ValueError:
        return None


def _sc_guard_call(fn_name, *args, **kwargs):
    if fn_name == "_lock_is_live" and args:
        stem = args[0]
        if not isinstance(stem, str) or _sc_os.path.basename(stem) != stem or stem in (".", "..", ""):
            raise ValueError(f"unsafe lock stem: {stem!r}")
    for val in list(args) + list(kwargs.values()):
        if isinstance(val, (str, _sc_Path)) and (".." in str(val).split("/") or ".." in str(val).split("\\")):
            raise ValueError(f"path traversal rejected in {fn_name}: {val!r}")
# --- /TMU SINK CONTAINMENT ---


# --- TMU SSE LOG STREAM ---
import os as _sse_os
import time as _sse_time
from pathlib import Path as _sse_Path
from flask import Response as _sse_Response, jsonify as _sse_jsonify, request as _sse_req


def _sse_resolve_log(name):
    if not name or not isinstance(name, str) or name in (".", ".."):
        return None
    if _sse_os.path.basename(name) != name:
        return None
    log_root = _sse_os.environ.get("MASTER_LOG_DIR") or _sse_os.path.join(
        _sse_os.environ.get("MASTER_STORAGE") or _sse_os.path.expanduser("~/.termux_master"),
        "logs",
    )
    base = _sse_Path(log_root).expanduser().resolve()
    cand = (base / name).resolve()
    try:
        cand.relative_to(base)
    except ValueError:
        return None
    return cand if cand.is_file() else None


@app.route("/api/logs/stream", methods=["GET"])
def _sse_stream_logs():
    log_path = _sse_resolve_log(_sse_req.args.get("name", "dashboard.log"))
    if log_path is None:
        return _sse_jsonify({"error": "invalid or missing log file"}), 400

    def _events():
        with log_path.open("r", encoding="utf-8", errors="replace") as fh:
            fh.seek(0, _sse_os.SEEK_END)
            while True:
                line = fh.readline()
                if line:
                    yield f"data: {line.rstrip()}\n\n"
                else:
                    yield ": keepalive\n\n"
                    _sse_time.sleep(1.0)

    return _sse_Response(
        _events(),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
# --- /TMU SSE LOG STREAM ---


if __name__ == "__main__":
    _ensure_dirs()
    default_host = "0.0.0.0" if DASHBOARD_TOKEN else "127.0.0.1"
    host = os.environ.get("MASTER_DASHBOARD_HOST", default_host)
    if not DASHBOARD_TOKEN and host not in ("127.0.0.1", "localhost"):
        sys.exit("Refusing to bind non-loopback without MASTER_DASHBOARD_TO"
                 "KEN set.")
    port = int(os.environ.get("MASTER_DASHBOARD_PORT", "5000"))
    app.run(host=host, port=port, debug=False)

# --- TMU Bearer & Env Token Alignment ---
import hmac as _tmu_hmac
import os as _tmu_os


def _tmu_expected_token() -> str:
    env_tok = _tmu_os.environ.get("MASTER_DASHBOARD_TOKEN", "").strip()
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


def _tmu_extract_bearer(headers) -> str:
    auth = (headers.get("Authorization") or "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return (headers.get("X-Dashboard-Token") or headers.get("X-Auth-Token") or "").strip()


def _tmu_token_valid(provided: str) -> bool:
    expected = _tmu_expected_token()
    if not expected or not provided:
        return False
    return _tmu_hmac.compare_digest(expected.encode("utf-8"), provided.encode("utf-8"))

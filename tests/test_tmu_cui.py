from __future__ import annotations

import importlib.util
import io
import json
import os
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock


def _load_cui_module():
    cui_path = Path(__file__).resolve().parent.parent / "lib/ultra/tmu_cui.py"
    spec = importlib.util.spec_from_file_location("tmu_cui", str(cui_path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load {cui_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _FakeDashboardHandler(BaseHTTPRequestHandler):
    expected_token = "devtoken"
    received_requests: list[tuple[str, str, dict[str, str], str]] = []
    log_lines = [
        "2026-12-02T05:00:00Z INFO dag=alpha step=init",
        "2026-12-02T05:00:01Z INFO dag=alpha step=extract",
        "2026-12-02T05:00:02Z WARN dag=alpha step=retry",
        "2026-12-02T05:00:03Z INFO dag=alpha step=complete",
    ]

    def log_message(self, format: str, *args: object) -> None:
        return

    def _authorized(self) -> bool:
        auth = self.headers.get("Authorization", "")
        return auth == f"Bearer {self.expected_token}"

    def _send_json(self, code: int, payload: dict) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8") if length else ""
        self.received_requests.append(("POST", self.path, dict(self.headers), body))
        if not self._authorized():
            self._send_json(401, {"error": "Unauthorized"})
            return
        if self.path == "/api/dags/alpha/run":
            self._send_json(200, {"status": "started", "dag": "alpha", "run_id": "run-101"})
            return
        self._send_json(404, {"error": "Not found"})

    def do_GET(self) -> None:
        self.received_requests.append(("GET", self.path, dict(self.headers), ""))
        if not self._authorized():
            self._send_json(401, {"error": "Unauthorized"})
            return
        if self.path.startswith("/api/logs"):
            self._send_json(200, {"lines": list(self.log_lines)})
            return
        self._send_json(404, {"error": "Not found"})


class TestTmuCuiRunAndLogs(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        _FakeDashboardHandler.received_requests = []
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _FakeDashboardHandler)
        cls.host, cls.port = cls.server.server_address
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def setUp(self) -> None:
        _FakeDashboardHandler.received_requests.clear()
        self.cui = _load_cui_module()

    def _run_cli(self, argv: list[str], token: str | None = "devtoken") -> tuple[int, str, str]:
        stdout_buf = io.StringIO()
        stderr_buf = io.StringIO()
        env_patch = {"MASTER_DASHBOARD_TOKEN": token} if token is not None else {}
        with mock.patch.dict(os.environ, env_patch, clear=False):
            if token is None:
                os.environ.pop("MASTER_DASHBOARD_TOKEN", None)
            with redirect_stdout(stdout_buf), redirect_stderr(stderr_buf):
                rc = self.cui.main(
                    ["--host", self.host, "--port", str(self.port), *argv]
                )
        return rc, stdout_buf.getvalue(), stderr_buf.getvalue()

    def test_run_subcommand_sends_bearer_and_params(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tmu_cui_test_") as tmp_dir:
            params_file = Path(tmp_dir) / "run_params.json"
            params_file.write_text('{"dry_run": true, "retries": 2}', encoding="utf-8")
            params_str = params_file.read_text(encoding="utf-8")

            rc, out, err = self._run_cli(["run", "alpha", "--params", params_str])

        self.assertEqual(rc, 0, err)
        self.assertIn("run-101", out)

        post_calls = [r for r in _FakeDashboardHandler.received_requests if r[0] == "POST"]
        self.assertEqual(len(post_calls), 1)
        _, path, headers, body = post_calls[0]
        self.assertEqual(path, "/api/dags/alpha/run")
        self.assertEqual(headers.get("Authorization"), "Bearer devtoken")
        parsed = json.loads(body)
        self.assertEqual(parsed["dag"], "alpha")
        self.assertEqual(parsed["params"], {"dry_run": True, "retries": 2})

    def test_run_rejects_invalid_json_params(self) -> None:
        rc, _, err = self._run_cli(["run", "alpha", "--params", "{bad-json"])
        self.assertEqual(rc, 2)
        self.assertIn("Invalid --params JSON", err)

    def test_logs_subcommand_tails_requested_lines(self) -> None:
        rc, out, err = self._run_cli(["logs", "--dag", "alpha", "--lines", "2"])
        self.assertEqual(rc, 0, err)
        lines = [line for line in out.strip().splitlines() if line]
        self.assertEqual(lines[-2:], [
            "2026-12-02T05:00:02Z WARN dag=alpha step=retry",
            "2026-12-02T05:00:03Z INFO dag=alpha step=complete",
        ])

    def test_logs_follow_stops_cleanly_on_keyboard_interrupt(self) -> None:
        with mock.patch.object(self.cui.time, "sleep", side_effect=KeyboardInterrupt):
            rc, out, err = self._run_cli(
                ["logs", "--dag", "alpha", "--follow", "--interval", "0.2"]
            )
        self.assertEqual(rc, 0, err)
        self.assertIn("step=init", out)
        self.assertIn("step=complete", out)

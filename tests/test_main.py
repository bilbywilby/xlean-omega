import dataclasses
import importlib
import os
import runpy
import subprocess
import sys
from pathlib import Path

import pytest


@dataclasses.dataclass
class _DummyResp:
    ok: bool


class _ObjResp:
    def __init__(self, val: int) -> None:
        self.val = val


def test_cli_execution():
    repo_root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(repo_root) if not existing_pp else f"{repo_root}:{existing_pp}"
    result = subprocess.run(
        [sys.executable, "-m", "src.main", "--payload", "test"],
        cwd=str(repo_root),
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "ok" in result.stdout


def test_build_cli_and_main(monkeypatch, capsys):
    src_pkg = importlib.import_module("src")
    monkeypatch.delitem(sys.modules, "src.main", raising=False)
    monkeypatch.delattr(src_pkg, "main", raising=False)

    monkeypatch.setattr(sys, "argv", ["main.py", "--payload", "dunder"])
    runpy.run_module("src.main", run_name="__main__")
    dunder_out = capsys.readouterr().out
    assert "ok" in dunder_out

    main_mod = importlib.import_module("src.main")
    parser = main_mod.build_cli()
    args = parser.parse_args(["--payload", '{"msg": "hello"}', "--pretty", "--user-id", "ops"])
    assert args.payload == '{"msg": "hello"}'
    assert args.pretty is True
    assert args.user_id == "ops"
    assert main_mod._parse_payload('{"msg": "hello"}') == {"msg": "hello"}
    assert main_mod._parse_payload("plain") == {"msg": "plain"}
    assert main_mod._to_json_ready(_DummyResp(ok=True)) == {"ok": True}
    assert main_mod._to_json_ready({"a": 1}) == {"a": 1}
    assert main_mod._to_json_ready(_ObjResp(7)) == {"val": 7}
    assert main_mod._to_json_ready(42) == "42"

    monkeypatch.setattr(sys, "argv", ["xlean-main", "--payload", '{"msg": "ping"}', "--pretty"])
    main_mod.main()
    captured = capsys.readouterr()
    assert "ok" in captured.out

    monkeypatch.setattr(sys, "argv", ["xlean-main", "--payload", "raw"])
    main_mod.main()
    raw_out = capsys.readouterr().out
    assert "ok" in raw_out


def test_handle_sigint(capsys):
    main_mod = importlib.import_module("src.main")
    with pytest.raises(SystemExit) as exc:
        main_mod._handle_sigint(2, None)
    assert exc.value.code == 0
    assert "shutdown" in capsys.readouterr().out.lower()

import os
import subprocess
import sys
from pathlib import Path

from src.main import build_cli, main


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
    parser = build_cli()
    args = parser.parse_args(["--payload", "hello"])
    assert args.payload == "hello"
    monkeypatch.setattr(sys, "argv", ["xlean-main", "--payload", "ping"])
    main()
    captured = capsys.readouterr()
    assert "ok" in captured.out


def test_handle_sigint(capsys):
    import pytest
    from src.main import _handle_sigint

    with pytest.raises(SystemExit) as exc:
        _handle_sigint(2, None)
    assert exc.value.code == 0
    assert "shutdown" in capsys.readouterr().out.lower()

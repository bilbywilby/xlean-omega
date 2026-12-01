from __future__ import annotations

import importlib.util
from pathlib import Path


def _load_repo_verify():
    repo_root = Path(__file__).resolve().parents[1]
    script_path = repo_root / "scripts" / "repo_verify.py"
    spec = importlib.util.spec_from_file_location("repo_verify", script_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_manifest_write_and_verify_cycle(tmp_path: Path) -> None:
    rv = _load_repo_verify()
    pkg_dir = tmp_path / "sample_pkg"
    pkg_dir.mkdir(parents=True)
    (pkg_dir / "hello.txt").write_text("hello world\n", encoding="utf-8")
    (pkg_dir / "ignored.tmp").write_text("temp\n", encoding="utf-8")

    rc = rv.main(["--root", str(pkg_dir), "manifest-write"])
    assert rc == 0
    manifest_file = pkg_dir / "MANIFEST.sha256"
    assert manifest_file.is_file()
    content = manifest_file.read_text(encoding="utf-8")
    assert "./hello.txt" in content
    assert "ignored.tmp" not in content

    assert rv.main(["--root", str(pkg_dir), "manifest-check"]) == 0

    (pkg_dir / "hello.txt").write_text("tampered\n", encoding="utf-8")
    assert rv.main(["--root", str(pkg_dir), "manifest-check"]) == 1

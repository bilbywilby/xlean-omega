import hashlib
from pathlib import Path

from src.utils import atomic_write, gen_secret, sha256_hex


def test_sha256():
    assert sha256_hex(b"duck") == "2d2370db2447ff8cf4f3accd68c85aa119a9c893effd200a9b69176e9fc5eb98"
    assert sha256_hex(b"duck") == hashlib.sha256(b"duck").hexdigest()


def test_atomic_write_and_permissions(tmp_path: Path):
    target = tmp_path / "out.bin"
    payload = b"fortress-omega-data"
    atomic_write(target, payload, mode=0o600)
    assert target.read_bytes() == payload
    assert (target.stat().st_mode & 0o777) == 0o600
    assert not target.with_suffix(".tmp").exists()


def test_gen_secret():
    s1 = gen_secret(16)
    s2 = gen_secret(16)
    assert len(s1) == 32
    assert len(s2) == 32
    assert s1 != s2


def test_helpers_safe_listdir_read_log_human_uptime(tmp_path: Path, monkeypatch):
    from src.utils import human_uptime, read_log, safe_listdir

    assert safe_listdir(tmp_path / "missing") == []
    file_target = tmp_path / "single.txt"
    file_target.write_text("x", encoding="utf-8")
    assert safe_listdir(file_target) == []

    sub = tmp_path / "dir"
    sub.mkdir()
    (sub / "b.log").write_text("b", encoding="utf-8")
    (sub / "a.log").write_text("a", encoding="utf-8")
    assert safe_listdir(sub) == ["a.log", "b.log"]

    monkeypatch.setattr(
        Path, "iterdir", lambda self: (_ for _ in ()).throw(OSError("denied"))
    )
    assert safe_listdir(sub) == []
    monkeypatch.undo()

    log_file = tmp_path / "app.log"
    log_file.write_bytes(b"0123456789abcdef")
    assert read_log(log_file, max_bytes=6) == "abcdef"
    assert read_log(tmp_path / "nope.log") == ""

    assert human_uptime(0) == "0s"
    assert human_uptime(-5) == "0s"
    assert human_uptime(3661) == "1h 1m 1s"
    assert human_uptime(90061) == "1d 1h 1m 1s"

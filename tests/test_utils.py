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

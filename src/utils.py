import os
import hashlib
import secrets
from pathlib import Path

def atomic_write(path: Path, data: bytes, mode: int = 0o600) -> None:
    """Write *data* atomically with strict permissions."""
    tmp = path.with_suffix('.tmp')
    tmp.write_bytes(data)
    tmp.chmod(mode)
    tmp.replace(path)

def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def gen_secret(num_bytes: int = 32) -> str:
    return secrets.token_hex(num_bytes)

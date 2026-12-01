from __future__ import annotations

import hashlib
import secrets
from pathlib import Path


def atomic_write(path: Path, data: bytes, mode: int = 0o600) -> None:
    """Write *data* atomically with strict permissions."""
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.chmod(mode)
    tmp.replace(path)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def gen_secret(num_bytes: int = 32) -> str:
    return secrets.token_hex(num_bytes)


def safe_listdir(path: str | Path) -> list[str]:
    target = Path(path)
    try:
        if not target.is_dir():
            return []
        return sorted(entry.name for entry in target.iterdir())
    except OSError:
        return []


def read_log(path: str | Path, max_bytes: int = 1_048_576) -> str:
    target = Path(path)
    try:
        raw = target.read_bytes()
        if len(raw) > max_bytes:
            raw = raw[-max_bytes:]
        return raw.decode("utf-8", errors="replace")
    except OSError:
        return ""


def human_uptime(seconds: float | int) -> str:
    total = max(0, int(seconds))
    days, rem = divmod(total, 86_400)
    hours, rem = divmod(rem, 3_600)
    minutes, secs = divmod(rem, 60)
    parts: list[str] = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if secs or not parts:
        parts.append(f"{secs}s")
    return " ".join(parts)

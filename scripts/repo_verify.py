from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import sys
from pathlib import Path


EXCLUDED_DIRS = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".venv",
    "venv",
}
EXCLUDED_FILES = {
    "MANIFEST.sha256",
    ".coverage",
}


def atomic_write_bytes(path: Path, data: bytes, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_bytes(data)
    tmp.chmod(mode)
    tmp.replace(path)


def atomic_write_text(path: Path, text: str, mode: int = 0o600) -> None:
    atomic_write_bytes(path, text.encode("utf-8"), mode=mode)


def _should_skip(rel_parts: tuple[str, ...], name: str) -> bool:
    if any(part in EXCLUDED_DIRS for part in rel_parts):
        return True
    if name in EXCLUDED_FILES or name.endswith(".tmp"):
        return True
    return False


def collect_file_digests(root: Path) -> dict[str, str]:
    digests: dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dp = Path(dirpath)
        rel_dir = dp.relative_to(root)
        dirnames[:] = sorted(
            d for d in dirnames if not _should_skip(rel_dir.parts + (d,), d)
        )
        for fname in sorted(filenames):
            rel_parts = rel_dir.parts if rel_dir != Path(".") else ()
            if _should_skip(rel_parts, fname):
                continue
            fpath = dp / fname
            rel_str = f"./{fpath.relative_to(root).as_posix()}"
            digests[rel_str] = hashlib.sha256(fpath.read_bytes()).hexdigest()
    return dict(sorted(digests.items(), key=lambda item: item[0]))


def build_manifest(root: Path) -> str:
    digests = collect_file_digests(root)
    lines = [f"{digest}  {rel_str}" for rel_str, digest in digests.items()]
    return "\n".join(lines) + ("\n" if lines else "")


def verify_manifest(
    root: Path, manifest_path: Path, strict: bool = False
) -> tuple[bool, list[str]]:
    errors: list[str] = []
    if not manifest_path.is_file():
        return False, [f"Missing manifest: {manifest_path}"]

    raw_lines = manifest_path.read_text(encoding="utf-8").splitlines()
    lines = [ln for ln in raw_lines if ln.strip()]
    expected_map: dict[str, str] = {}

    for idx, ln in enumerate(lines, start=1):
        parts = ln.split("  ", 1)
        if len(parts) != 2:
            errors.append(f"Malformed manifest entry on line {idx}: {ln}")
            continue
        expected_hash, rel_name = parts
        norm_name = rel_name if rel_name.startswith("./") else f"./{rel_name}"
        expected_map[norm_name] = expected_hash
        target = (root / norm_name).resolve()
        if not target.is_file():
            errors.append(f"Missing file: {norm_name}")
            continue
        actual_hash = hashlib.sha256(target.read_bytes()).hexdigest()
        if actual_hash != expected_hash:
            errors.append(
                f"Checksum mismatch: {norm_name} "
                f"(expected {expected_hash[:12]}..., got {actual_hash[:12]}...)"
            )

    if strict:
        current_map = collect_file_digests(root)
        for rel_str in sorted(set(current_map) - set(expected_map)):
            errors.append(f"Untracked/unmanifested file in strict mode: {rel_str}")

    return len(errors) == 0, errors


def _run_cmd(cmd: list[str], cwd: Path) -> int:
    proc = subprocess.run(cmd, cwd=str(cwd))
    return proc.returncode


def _remove_path(target: Path) -> None:
    if not target.exists() and not target.is_symlink():
        return
    if target.is_dir() and not target.is_symlink():
        for child in sorted(target.rglob("*"), reverse=True):
            if child.is_file() or child.is_symlink():
                child.unlink()
            elif child.is_dir():
                child.rmdir()
        target.rmdir()
    else:
        target.unlink()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Repository build and manifest helper"
    )
    parser.add_argument("--root", default=".", help="Repository root path")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser(
        "manifest-write", help="Atomically regenerate MANIFEST.sha256"
    )
    check_parser = sub.add_parser(
        "manifest-check", help="Verify MANIFEST.sha256 checksums (read-only)"
    )
    check_parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail if unmanifested files exist in the workspace",
    )
    sub.add_parser(
        "build-check",
        help="Run flake8, pytest with coverage, and clean artifacts",
    )

    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    manifest_file = root / "MANIFEST.sha256"

    if args.cmd == "manifest-write":
        content = build_manifest(root)
        atomic_write_text(manifest_file, content, mode=0o600)
        ok, errors = verify_manifest(root, manifest_file, strict=False)
        if not ok:
            for err in errors:
                print(err, file=sys.stderr)
            print(
                "Manifest verification failed immediately after write",
                file=sys.stderr,
            )
            return 1
        print(f"Wrote and verified {manifest_file}")
        return 0

    if args.cmd == "manifest-check":
        ok, errors = verify_manifest(root, manifest_file, strict=args.strict)
        if ok:
            print("MANIFEST.sha256: OK")
            return 0
        print("MANIFEST.sha256: FAILED", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    if args.cmd == "build-check":
        cmds = [
            ["flake8", "."],
            ["pytest", "--cov=src", "--cov-report=term-missing", "-q"],
        ]
        for cmd in cmds:
            rc = _run_cmd(cmd, root)
            if rc != 0:
                return rc
        for artifact in (root / ".coverage", root / ".pytest_cache"):
            _remove_path(artifact)
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())

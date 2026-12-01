# xlean-omega

Termux Master Ultra automation and Flask dashboard runtime for DAG execution, path-confined log streaming, and zero-dependency resilience utilities.

## Quick Start

```bash
cd ~/projects/xlean-omega
./install.sh --dry-run
./install.sh
make dist
python3 -m pytest -q
```

## Install

Run `./install.sh` to provision `$HOME/bin` (`0700`) and guard `$HOME/.bashrc` (`0600`) with an idempotent `PATH` entry. Pass `--dry-run` to preview actions without modifying files.

## Environment

* `MASTER_STORAGE` (default: `$HOME/.termux_master`): Base state root for `dags/`, `logs/`, and `locks/`.
* `MASTER_LOG_DIR`: Override directory for rotating `0600` dashboard logs (`TM_LOG_MAX_BYTES`, `TM_LOG_BACKUPS`, `TM_LOG_LEVEL`).
* `MASTER_DASH_HOST` / `MASTER_DASH_PORT` (or `--host` / `--port`): Dashboard bind address and port (`TM_ALLOW_OPEN_BIND=1` overrides non-loopback token requirement).
* `TM_CSRF_SECRET` / `TM_CSRF_TTL`: HMAC secret and token TTL (default `43200` seconds) for `POST` protection.

## Security

* **Fail-closed confinement:** Path lookups validate basenames and `Path.resolve()` containment under allowed roots (`DAGS_DIR`, `LOCKS_DIR`, `LOGS_DIR`).
* **CSRF & token checks:** Enforces `X-CSRF-Token` / `tm_csrf` HMAC verification on non-read methods and refuses unauthenticated non-loopback binds by default.
* **Strict POSIX permissions:** Uses `umask 077`, `0700` directories, `0600` state/log files, and atomic temp-file replacements.

## DAG Execution

Place `.py` DAG definitions under `$MASTER_STORAGE/dags/` and trigger runs via `POST /api/run` or the CLI wrapper, using `GET /api/logs/stream` (`text/event-stream`) to tail logs.

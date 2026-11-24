# Architecture Decision Record (ADR) – XLean Omega

## 1. Goal
Provide a minimal, pure‑Python micro‑service with zero‑dependency runtime, strict typing, and automated hardening.

## 2. Threat Model
| Threat                | Mitigation                                 |
|-----------------------|--------------------------------------------|
| Code injection        | Pure functions, no eval/exec, immutable dataclasses |
| Data leakage          | All file writes use \`atomic_write\` with 0600 perms |
| Dependency attacks    | Pin exact versions in \`pyproject.toml\`    |
| Runtime tampering     | Run under a non‑root user; CI runs static analysis |

"""Load secrets for the notebooks without ever printing their values.

Usage (from a notebook in notebooks/<layer>/):
    import sys; sys.path.insert(0, "../..")
    from load_secrets import load_secrets
    load_secrets()

Reads agent-defense-bench/.env into os.environ (variables already set in the
environment win). Prints only "set" / "missing" per variable.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VARS = ["OPENROUTER_API_KEY", "GROQ_API_KEY", "HF_TOKEN", "SSL_CERT_FILE", "REQUESTS_CA_BUNDLE"]
REQUIRED = {"OPENROUTER_API_KEY"}  # GROQ_API_KEY stays in .env but is not used for paper runs (2026-10-30)


def _parse_env_file(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.exists():
        return out
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        val = val.split(" #", 1)[0].strip().strip('"').strip("'")
        out[key.strip()] = val
    return out


def load_secrets(env_path: str | Path | None = None, verbose: bool = True) -> dict[str, str]:
    """Load .env into os.environ; return {var: 'set'|'missing'}."""
    path = Path(env_path) if env_path else ROOT / ".env"
    for key, val in _parse_env_file(path).items():
        if key in VARS and val and not os.environ.get(key):
            os.environ[key] = val
    status = {v: ("set" if os.environ.get(v) else "missing") for v in VARS}
    if verbose:
        for v, s in status.items():
            tag = "" if v in REQUIRED else " (optional)"
            print(f"{v:<22}{s}{tag}")
    return status


if __name__ == "__main__":
    load_secrets()

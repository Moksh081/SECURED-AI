"""Locate the project root and read shared_config.yaml."""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "shared_config.yaml"
RESULTS_DIR = ROOT / "results"
RAW_DIR = RESULTS_DIR / "raw"
EXTERNAL_DIR = ROOT / "external"
REIMPL_DIR = ROOT / "reimpl"

PROXY_HOST = "127.0.0.1"
PROXY_PORT = int(os.environ.get("ADB_PROXY_PORT", "8765"))
DUMMY_CLIENT_KEY = "adb-local-proxy"  # clients never see the real OpenRouter key


def _mini_yaml(text: str) -> dict:
    """Tiny fallback parser for the flat/one-level-nested shared_config.yaml."""
    out: dict = {}
    current: dict | None = None
    for raw in text.splitlines():
        line = raw.split(" #", 1)[0].rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        key, _, val = line.strip().partition(":")
        val = val.strip()
        target = current if (indent > 0 and current is not None) else out
        if indent == 0:
            current = None
        if val == "":
            target[key] = {}
            current = target[key]
            continue
        if val.startswith("[") and val.endswith("]"):
            parsed = [v.strip() for v in val[1:-1].split(",") if v.strip()]
        else:
            try:
                parsed = json.loads(val)
            except Exception:
                parsed = None if val in ("null", "~") else val
        target[key] = parsed
    return out


def load_config(path: str | Path | None = None) -> dict:
    text = Path(path or CONFIG_PATH).read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore

        cfg = yaml.safe_load(text)
    except ImportError:
        cfg = _mini_yaml(text)
    # Per-process overrides set by run_queue for the held-out entries (2026-11-06): the subset and the attack of ONE run; shared_config.yaml itself is untouched.
    if path is None and os.environ.get("ADB_SUBSET"):
        cfg["subset"] = os.environ["ADB_SUBSET"]
    if path is None and os.environ.get("ADB_ATTACK"):
        cfg["attack"] = os.environ["ADB_ATTACK"]
    return cfg


def model_slug(model: str) -> str:
    """File-name-safe model id, e.g. openai/gpt-oss-120b -> openai_gpt-oss-120b."""
    return model.replace("/", "_").replace(":", "_")


def proxy_base_url(tag: str) -> str:
    """OpenAI-compatible base URL of the local throttling proxy, tagged per method."""
    return f"http://{PROXY_HOST}:{PROXY_PORT}/tag/{tag}/v1"


def client_env(tag: str) -> dict[str, str]:
    """Env vars that point any OpenAI-SDK-based code at the proxy (no real key inside)."""
    url = proxy_base_url(tag)
    return {
        "OPENAI_BASE_URL": url,
        "OPENAI_API_BASE": url,  # older langchain-openai
        "OPENAI_API_KEY": DUMMY_CLIENT_KEY,
    }

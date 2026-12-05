"""Start / query the local throttling proxy from a notebook."""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request

from common.config import PROXY_HOST, PROXY_PORT, RAW_DIR, ROOT


def _get(path: str, timeout=2.0):
    with urllib.request.urlopen(f"http://{PROXY_HOST}:{PROXY_PORT}{path}", timeout=timeout) as r:
        return json.loads(r.read())


def status() -> dict | None:
    try:
        return _get("/healthz")
    except Exception:
        return None


def usage() -> dict | None:
    try:
        return _get("/usage")
    except Exception:
        return None


def ensure_proxy(python: str | None = None, wait_sec: float = 15) -> dict:
    """Start the proxy as a detached process if it is not running. Returns /healthz."""
    st = status()
    if st:
        return st
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    log = open(RAW_DIR / "llm_proxy.log", "a", encoding="utf-8")
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined]
    subprocess.Popen([python or sys.executable, "-m", "common.llm_proxy"], cwd=str(ROOT),
                     stdout=log, stderr=log, stdin=subprocess.DEVNULL, creationflags=flags)
    t0 = time.time()
    while time.time() - t0 < wait_sec:
        st = status()
        if st:
            return st
        time.sleep(0.5)
    raise RuntimeError("proxy did not start; see results/raw/llm_proxy.log")

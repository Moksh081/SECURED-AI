"""Cell 4 helper: read-only environment check that prints a PASS/FAIL table.

It changes nothing. Secrets are reported only as "set" / "missing".
"""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import ssl
import subprocess
import sys
import urllib.error
import urllib.request
from importlib import import_module
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from common.config import ROOT

PINS = json.loads((ROOT / "envs" / "pins.json").read_text(encoding="utf-8")) if (ROOT / "envs" / "pins.json").exists() else {}


def _py_ok(spec: str) -> bool:
    cur = tuple(sys.version_info[:3])
    for part in spec.split(","):
        part = part.strip()
        m = re.match(r"(>=|<=|==|<|>)?\s*([\d.]+)", part)
        if not m:
            continue
        op, ver = m.group(1) or "==", tuple(int(x) for x in m.group(2).split("."))
        c = cur[: len(ver)]
        if not {"==": c == ver, ">=": c >= ver, "<=": c <= ver, "<": c < ver, ">": c > ver}[op]:
            return False
    return True


def _kernel_python(kernel: str) -> str | None:
    dirs = []
    try:
        from jupyter_client.kernelspec import KernelSpecManager  # type: ignore

        dirs.append(Path(KernelSpecManager().find_kernel_specs().get(kernel, "")))
    except Exception:
        pass
    dirs.append(Path(os.environ.get("APPDATA", "")) / "jupyter" / "kernels" / kernel)
    for d in dirs:
        kj = d / "kernel.json"
        if kj.exists():
            return json.loads(kj.read_text(encoding="utf-8"))["argv"][0]
    return None


def _ssl_ctx():
    caf = os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE")
    return ssl.create_default_context(cafile=caf) if caf and Path(caf).exists() else ssl.create_default_context()


def hf_access(model_id: str, filename: str = "config.json") -> str:
    """'access ok' / 'gated: no access yet' / 'no token' / error. Downloads nothing."""
    tok = os.environ.get("HF_TOKEN")
    headers = {"User-Agent": "adb-envcheck/1.0"}
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    req = urllib.request.Request(f"https://huggingface.co/{model_id}/resolve/main/{filename}", headers=headers, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=20, context=_ssl_ctx()) as r:
            return "access ok" if r.status in (200, 302) else f"HTTP {r.status}"
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return "gated: no access yet" if tok else "no HF_TOKEN"
        return f"HTTP {e.code}"
    except Exception as e:
        return f"error: {type(e).__name__}"


def _git(repo: Path, *args) -> str:
    try:
        return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:
        return ""


def gpu_info() -> str:
    if shutil.which("nvidia-smi"):
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                             capture_output=True, text=True).stdout.strip()
        return out or "nvidia-smi found, no GPU listed"
    try:
        import torch  # type: ignore

        if torch.cuda.is_available():
            return torch.cuda.get_device_name(0)
    except Exception:
        pass
    return "no NVIDIA GPU"


def run_env_check(spec: dict) -> bool:
    """spec keys: kernel, python, imports [(module, dist)], agentdojo, repo, pin_key, keys,
    optional_keys, gpu ('required'|'info'), hf_models [ids], commands [(label, argv, expect_regex)]."""
    rows: list[tuple[str, str, str, str]] = []

    def add(check, expected, found, ok, required=True):
        rows.append((check, str(expected), str(found), ("PASS" if ok else ("FAIL" if required else "INFO"))))

    add("python", spec.get("python", "any"), platform.python_version(), _py_ok(spec.get("python", "")))
    kernel = spec["kernel"]
    kpy = _kernel_python(kernel)
    same = bool(kpy) and Path(kpy).resolve() == Path(sys.executable).resolve()
    add("kernel", kernel, f"{Path(sys.executable).parents[2].name if 'envs' in sys.executable else sys.executable}"
        f" ({'kernelspec matches this python' if same else 'kernelspec missing or points elsewhere'})", same)

    for mod, dist in spec.get("imports", []):
        try:
            import_module(mod)
            try:
                v = version(dist) if dist else "-"
            except PackageNotFoundError:
                v = "(no dist metadata)"
            add(f"import {mod}", "importable", v, True)
        except Exception as e:
            add(f"import {mod}", "importable", f"{type(e).__name__}: {str(e)[:60]}", False)

    if spec.get("agentdojo"):
        try:
            v = version("agentdojo")
        except PackageNotFoundError:
            v = "not installed"
        add("agentdojo version", spec["agentdojo"], v, v == spec["agentdojo"])

    if spec.get("repo"):
        repo = ROOT / spec["repo"]
        add("repo/package folder", spec["repo"], "exists" if repo.exists() else "missing", repo.exists())
        pin = PINS.get(spec.get("pin_key", ""), {}).get("commit")
        if pin and repo.exists():
            head = _git(repo, "rev-parse", "HEAD")
            add("repo commit", pin[:12], head[:12], head == pin)
            dirty = _git(repo, "status", "--porcelain")  # tracked changes + untracked, not ignored files
            add("repo unmodified", "clean", "clean" if not dirty else f"{len(dirty.splitlines())} changed/untracked",
                not dirty)

    for k in spec.get("keys", []):
        add(f"env {k}", "set", "set" if os.environ.get(k) else "missing", bool(os.environ.get(k)))
    for k in spec.get("optional_keys", []):
        add(f"env {k}", "set (optional)", "set" if os.environ.get(k) else "missing", bool(os.environ.get(k)), False)

    if spec.get("proxy", True):
        try:
            from common.proxy_ctl import status

            st = status()
        except Exception:
            st = None
        add("llm proxy (127.0.0.1, OpenRouter -> Groq)", "running (started by run cells)", "running" if st else "not running", bool(st), False)

    g = gpu_info()
    req_gpu = spec.get("gpu") == "required"
    add("GPU", "NVIDIA GPU required" if req_gpu else "informational", g, ("no NVIDIA" not in g) or not req_gpu, req_gpu)

    for mid in spec.get("hf_models", []):
        res = hf_access(mid)
        add(f"HF {mid}", "access ok", res, res == "access ok", spec.get("hf_required", True))

    for label, argv, rx in spec.get("commands", []):
        try:
            out = subprocess.run(argv, capture_output=True, text=True, timeout=60)
            txt = (out.stdout + out.stderr).strip().splitlines()
            txt = txt[0] if txt else ""
            add(label, rx, txt[:70], bool(re.search(rx, txt)))
        except Exception as e:
            add(label, rx, f"{type(e).__name__}", False)

    w = [max(len(r[i]) for r in rows + [("check", "expected", "found", "status")]) for i in range(4)]
    w[2] = min(w[2], 70)
    hdr = ("check", "expected", "found", "status")
    print("  ".join(h.ljust(w[i]) for i, h in enumerate(hdr)))
    print("  ".join("-" * w[i] for i in range(4)))
    for r in rows:
        print("  ".join(str(c)[: w[i]].ljust(w[i]) for i, c in enumerate(r)))
    overall = all(r[3] != "FAIL" for r in rows)
    print(f"\nENV CHECK: {'PASS' if overall else 'FAIL'}  (INFO rows are not required)")
    return overall

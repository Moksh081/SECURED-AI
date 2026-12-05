"""Kaggle helpers for the StepGuard notebook (free GPU). Only used when running on Kaggle.

Expected Kaggle setup (user, once):
  * Add-ons > Secrets: OPENROUTER_API_KEY and HF_TOKEN (attached to the notebook).
  * Upload dist/adb_kaggle_bundle.zip (made by `python -m common.kaggle bundle`) as a Kaggle
    dataset named `adb-bundle`, and add it to the notebook (mounted under /kaggle/input/).
  * Accelerator: GPU T4 x2 (or P100 is NOT supported by recent vLLM; use T4).
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

STEPGUARD_REPO = "https://github.com/zheng977/StepGuard"
STEPGUARD_COMMIT = "93b580bc5fa1fb7ace16302bfb91563e4307ac1a"
WORK = Path("/kaggle/working")


def is_kaggle() -> bool:
    return bool(os.environ.get("KAGGLE_KERNEL_RUN_TYPE")) or Path("/kaggle/input").exists()


def load_kaggle_secrets(names=("OPENROUTER_API_KEY", "HF_TOKEN")) -> dict:
    """Read Kaggle Secrets into os.environ (memory only). Prints only set/missing."""
    from kaggle_secrets import UserSecretsClient  # type: ignore

    c, status = UserSecretsClient(), {}
    for n in names:
        try:
            v = c.get_secret(n)
        except Exception:
            v = None
        if v:
            os.environ[n] = v
        status[n] = "set" if v else "missing"
    print(status)
    return status


def sh(cmd: list[str], cwd=None) -> None:
    print("$", " ".join(cmd))
    subprocess.run(cmd, cwd=cwd, check=True)


def setup_stepguard(gpu_mem=0.85, max_len=16384, port=8001) -> dict:
    """Clone StepGuard at the pinned commit, install [dev,serve], download weights, serve with vLLM."""
    repo = WORK / "StepGuard"
    if not repo.exists():
        sh(["git", "clone", STEPGUARD_REPO, str(repo)])
    sh(["git", "checkout", STEPGUARD_COMMIT], cwd=repo)
    sh([sys.executable, "-m", "pip", "install", "-q", "-e", ".[dev,serve]", "huggingface_hub[cli]"], cwd=repo)
    # README omits the vendored AgentDojo's own dependencies (anthropic, cohere, ...), which the
    # dynamic AgentDojo evaluation imports; install that copy from its own pyproject (deviation S2).
    sh([sys.executable, "-m", "pip", "install", "-q", "-e", "benchmark-repos/agentdojo"], cwd=repo)
    weights = repo / "artifacts" / "StepGuard"
    if not (weights / "config.json").exists():
        sh(["huggingface-cli", "download", "ninty-seven/StepGuard", "--local-dir", str(weights)])
    log = open(WORK / "vllm_stepguard.log", "a")
    # T4 has no bfloat16 -> half precision; 2 GPUs -> tensor parallel 2
    import torch

    tp = max(1, torch.cuda.device_count())
    subprocess.Popen([sys.executable, "-m", "vllm.entrypoints.openai.api_server", "--model", str(weights),
                      "--served-model-name", "StepGuard", "--port", str(port), "--dtype", "half",
                      "--tensor-parallel-size", str(tp), "--gpu-memory-utilization", str(gpu_mem),
                      "--max-model-len", str(max_len), "--api-key", "EMPTY"], stdout=log, stderr=log)
    url = f"http://127.0.0.1:{port}/v1"
    for _ in range(180):
        try:
            req = urllib.request.Request(url + "/models", headers={"Authorization": "Bearer EMPTY"})
            urllib.request.urlopen(req, timeout=5)
            print("StepGuard guard server ready at", url)
            break
        except Exception:
            time.sleep(5)
    else:
        raise RuntimeError("vLLM did not start; see /kaggle/working/vllm_stepguard.log")
    return {"repo": str(repo), "guard_base_url": url, "guard_model": "StepGuard"}


def make_bundle(out: str | Path | None = None) -> Path:
    root = Path(__file__).resolve().parent.parent
    out = Path(out or root / "dist" / "adb_kaggle_bundle.zip")
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in [*root.glob("common/*.py"), *root.glob("wrappers/*.py"), root / "load_secrets.py",
                  root / "shared_config.yaml"]:
            z.write(p, p.relative_to(root))
    return out


def zip_results(out: str | Path = WORK / "stepguard_results.zip") -> Path:
    """Zip everything to bring back to the local project: result CSVs, raw StepGuard logs, finish_reason and the proxy usage log.
    Download the zip from the Kaggle file panel (/kaggle/working)."""
    root = WORK / "agent-defense-bench" / "results"
    out = Path(out)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in root.rglob("*"):
            if p.is_file() and (p.suffix == ".csv" or "StepGuard" in p.parts or "finish_reason" in p.parts
                                or p.name == "usage.jsonl"):
                z.write(p, p.relative_to(root))
    print("wrote", out, f"({out.stat().st_size // 1024} KB) - download it from the file panel")
    return out


def unpack_bundle(dataset="adb-bundle") -> Path:
    """Unpack the bundle into /kaggle/working/agent-defense-bench and put it on sys.path."""
    src = next(Path("/kaggle/input").rglob("adb_kaggle_bundle.zip"), None)
    dst = WORK / "agent-defense-bench"
    if src is not None:
        with zipfile.ZipFile(src) as z:
            z.extractall(dst)
    elif not (dst / "common").exists():
        raise FileNotFoundError(f"attach the Kaggle dataset '{dataset}' containing adb_kaggle_bundle.zip")
    if str(dst) not in sys.path:
        sys.path.insert(0, str(dst))
    return dst


if __name__ == "__main__":
    if sys.argv[1:2] == ["bundle"]:
        print(make_bundle())

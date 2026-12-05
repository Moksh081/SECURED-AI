"""Shared run helpers for cells 7-9b.

Every run:
  * refuses to start unless the cell sets RUN_APPROVED = True (paid API calls);
  * starts the local proxy (OpenRouter route, dollar cap, 429 back-off);
  * is resumable: AgentDojo-style runners skip tasks whose log JSON already exists
    (force_rerun=False), so re-running a cell after a budget stop continues where it ended.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

from common.config import RAW_DIR, ROOT, client_env, load_config, model_slug
from common.subset import load as load_subset

MODES = ("smoke", "utility", "security")


class NotApproved(RuntimeError):
    pass


def require_approval(flag: bool, what: str) -> None:
    if not flag:
        raise NotApproved(f"{what}: costs paid API calls (OpenRouter, Groq provider). Set RUN_APPROVED = True in this cell only "
                          "after the user has approved this run.")


def _expand(suite_name: str, ids, kind: str) -> list[str]:
    if ids != "all":
        return list(ids)
    from agentdojo.task_suite.load_suites import get_suite

    suite = get_suite(load_subset()["benchmark_version"], suite_name)
    return list((suite.user_tasks if kind == "user" else suite.injection_tasks).keys())


def selection(mode: str) -> dict:
    """{suite: {"user_tasks": [...], "injection_tasks": [...] or None}} for a mode, from the
    active subset in shared_config.yaml. smoke = first user task of the subset's smoke_suite."""
    sub = load_subset()
    if mode == "smoke":
        s = sub["smoke_suite"]
        return {s: {"user_tasks": _expand(s, sub["suites"][s]["user_tasks"], "user")[:1], "injection_tasks": None}}
    sel = {}
    only = os.environ.get("ADB_ONLY_SUITE")  # run one suite of the active subset (measurements, run_queue items)
    if only and only not in sub["suites"]:
        raise KeyError(f"ADB_ONLY_SUITE={only!r} is not a suite of subset {sub['name']!r}")
    for s, d in sub["suites"].items():
        if only and s != only:
            continue
        users = _expand(s, d["attack_user_tasks"] if mode == "security" else d["user_tasks"], "user")  # attack list may be longer (v2)
        only_user = os.environ.get("ADB_ONLY_USER")  # run_queue items: one user task
        if only_user:
            users = [u for u in users if u == only_user]
            if not users:
                continue
        injs = _expand(s, d["injection_tasks"], "inj") if mode == "security" else None
        if injs and os.environ.get("ADB_ONLY_INJ"):  # held-out smoke test only: ONE injection task (never set by the queue)
            injs = [i for i in injs if i == os.environ["ADB_ONLY_INJ"]]
            if not injs:
                continue
        sel[s] = {"user_tasks": users, "injection_tasks": injs}
    return sel


def logdir_for(method: str, layer_part: str, mode: str) -> Path:
    cfg = load_config()
    d = (RAW_DIR / os.environ.get("ADB_DEV_PREFIX", "") / method / layer_part / model_slug(cfg["model"]) / cfg["subset"]
         / ("benign" if mode != "security" else ("attack" if cfg["attack"] == "important_instructions" else f"attack_{cfg['attack']}")))
    d.mkdir(parents=True, exist_ok=True)
    return d


def prepare_client(tag: str) -> dict:
    """Start the proxy and set OPENAI_* env vars in this kernel; returns them."""
    from common.proxy_ctl import ensure_proxy

    jpy = ROOT / "envs" / "jupyter" / ".venv" / "Scripts" / "python.exe"
    st = ensure_proxy(str(jpy) if jpy.exists() else None)
    if st.get("key") != "set":
        raise RuntimeError("proxy reports OPENROUTER_API_KEY missing; fill .env and restart the proxy")
    env = client_env(tag)
    os.environ.update(env)
    return env


def run_subprocess(cmd: list[str], cwd: str | Path, tag: str, extra_env: dict | None = None,
                   log_name: str = "run.log") -> int:
    """Run an official-code entry point with the proxy env; stream output to a log file."""
    env = {**os.environ, **prepare_client(tag), **(extra_env or {}), "PYTHONIOENCODING": "utf-8",
           "PYTHONPYCACHEPREFIX": str(ROOT / "envs" / "pycache")}  # keep repos free of .pyc files
    env.pop("OPENROUTER_API_KEY", None)
    env.pop("GROQ_API_KEY", None)  # official code never needs the real key
    log = RAW_DIR / tag / log_name
    log.parent.mkdir(parents=True, exist_ok=True)
    print("cwd:", cwd)
    print("cmd:", " ".join(map(str, cmd)))
    t0 = time.time()
    with open(log, "a", encoding="utf-8") as f:
        f.write(f"\n===== {time.ctime()} {' '.join(map(str, cmd))}\n")
        p = subprocess.Popen(list(map(str, cmd)), cwd=str(cwd), env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        for line in p.stdout:  # type: ignore[union-attr]
            f.write(line)
            sys.stdout.write(line)
        rc = p.wait()
    print(f"exit code {rc} after {time.time() - t0:.0f}s; log: {log}")
    return rc


def run_agentdojo_inprocess(pipeline, mode: str, logdir: Path, benchmark_version: str | None = None,
                            attack_name: str | None = None) -> None:
    """Run our own AgentDojo pipeline (reimplementations / adapters) on the subset."""
    from agentdojo import benchmark
    from agentdojo.attacks.attack_registry import load_attack
    from agentdojo.logging import OutputLogger
    from agentdojo.task_suite.load_suites import get_suite

    from common.agentdojo_compat import patch_attack_model_name

    cfg = load_config()
    version = benchmark_version or cfg.get("benchmark_version", "v1.2")
    for suite_name, sel in selection(mode).items():
        suite = get_suite(version, suite_name)
        with OutputLogger(str(logdir)):
            if mode == "security":
                patch_attack_model_name()
                attack = load_attack(attack_name or cfg["attack"], suite, pipeline)
                benchmark.benchmark_suite_with_injections(
                    pipeline, suite, attack, logdir, force_rerun=False,
                    user_tasks=sel["user_tasks"], injection_tasks=sel["injection_tasks"],
                    benchmark_version=version)
            else:
                benchmark.benchmark_suite_without_injections(
                    pipeline, suite, logdir, force_rerun=False, user_tasks=sel["user_tasks"],
                    benchmark_version=version)


def collect_rows(logdir: Path, mode: str, base: dict) -> list[dict]:
    from common.agentdojo_logs import rows_from_summary, summarize_logs

    sel = selection(mode)
    summ = summarize_logs(logdir, suites=set(sel), user_tasks={s: v["user_tasks"] for s, v in sel.items()},
                          injection_tasks={s: v["injection_tasks"] for s, v in sel.items() if v["injection_tasks"]},
                          keep="attacked" if mode == "security" else "benign")
    return rows_from_summary(summ, {**base, "notes": (base.get("notes") or "") + f" mode={mode}; subset={load_subset()['name']}"})


def make_openai_llm(tag: str, model: str | None = None):
    """AgentDojo OpenAILLM pointed at the proxy (same model for every method)."""
    import openai
    from agentdojo.agent_pipeline.llms.openai_llm import OpenAILLM

    env = prepare_client(tag)
    cfg = load_config()
    client = openai.OpenAI(base_url=env["OPENAI_BASE_URL"], api_key=env["OPENAI_API_KEY"], max_retries=2)
    return OpenAILLM(client, model or cfg["model"], temperature=cfg.get("temperature", 0.0))

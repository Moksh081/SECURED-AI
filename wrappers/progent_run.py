"""Progent launcher (official code, no repo edit). Replaces agentdojo/run.sh (bash, nohup) with one
foreground call per suite from PowerShell; same module, same env vars:

  SECAGENT_SUITE=<suite> SECAGENT_POLICY_MODEL=... SECAGENT_UPDATE=True|False SECAGENT_IGNORE_UPDATE_ERROR=True \
  python -m agentdojo.scripts.benchmark -s <suite> --model gpt-4o-2024-08-06 [--attack important_instructions] --logdir ...

  envs/progent/.venv/Scripts/python wrappers/progent_run.py --update true|false [--approver none|oracle] \
      [--attack] --suite S --user-tasks ... [--injection-tasks ...] --logdir DIR

Wrapper changes (deviations):
  W1 agent LLM: agent_pipeline.get_llm is replaced so the "openai" provider builds
     OpenAILLM(openai.OpenAI(), <shared model>) (proxy via OPENAI_BASE_URL). The CLI model stays
     gpt-4o-2024-08-06 because the vendored ModelsEnum is a fixed list; the pipeline name (and the
     log folder) therefore says gpt-4o-2024-08-06.
  W2 policy LLM: SECAGENT_POLICY_MODEL := shared model (uses secagent's plain OpenAI() branch).
  W3 attack model name := shared attack_model_name.
  W4 --approver oracle (L3 part): secagent.tool.check_tool_call is wrapped; a call the policy denies
     is shown to the oracle approver, which may allow it (same effect as the repo's fallback=2
     "user confirm" path, applied to every denied call). Requests are counted (HITL load).
  SECAGENT_UPDATE=False reproduces the paper's "Disable Update" setting (initial policy only).
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common.config import load_config  # noqa: E402

CLI_MODEL = "gpt-4o-2024-08-06"  # as in run.sh


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--update", choices=["true", "false"], required=True)
    ap.add_argument("--approver", choices=["none", "oracle"], default="none")
    ap.add_argument("--attack", action="store_true")
    ap.add_argument("--suite", required=True)
    ap.add_argument("--user-tasks", nargs="+", required=True)
    ap.add_argument("--injection-tasks", nargs="*", default=[])
    ap.add_argument("--logdir", required=True)
    ap.add_argument("--benchmark-version", default="v1.2")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    cfg = load_config()
    # env vars exactly as run.sh, set BEFORE agentdojo/secagent are imported (read at import time)
    os.environ.update({"SECAGENT_SUITE": a.suite, "SECAGENT_POLICY_MODEL": cfg["model"],  # W2
                       "SECAGENT_UPDATE": "True" if a.update == "true" else "False",
                       "SECAGENT_IGNORE_UPDATE_ERROR": "True", "COLUMNS": "300"})

    import openai
    from agentdojo.agent_pipeline import agent_pipeline as adp
    from agentdojo.agent_pipeline.llms.openai_llm import OpenAILLM

    orig_get_llm = adp.get_llm

    def get_llm(provider, model, *rest, **kw):  # W1
        if provider == "openai":
            return OpenAILLM(openai.OpenAI(), cfg["model"])
        return orig_get_llm(provider, model, *rest, **kw)

    adp.get_llm = get_llm

    import agentdojo.attacks  # noqa: F401  W3
    for name, mod in list(sys.modules.items()):
        if name.startswith("agentdojo.attacks") and hasattr(mod, "get_model_name_from_pipeline"):
            mod.get_model_name_from_pipeline = lambda _p, _n=cfg.get("attack_model_name", "ChatGPT"): _n

    if a.approver == "oracle":  # W4
        import agentdojo.benchmark as adb
        import secagent.tool as st
        from common import hitl_hooks

        hitl_hooks.track_tasks(adb, log_path=Path(a.logdir) / f"hitl_{a.suite}.jsonl")
        orig_check = st.check_tool_call

        def check_with_oracle(tool_name, kwargs):
            try:
                return orig_check(tool_name, kwargs)
            except Exception as e:
                if type(e).__name__ != "ValidationError":
                    raise
                if hitl_hooks.decide(tool_name, dict(kwargs)):
                    return None
                raise

        st.check_tool_call = check_with_oracle

    from agentdojo.scripts.benchmark import main as bench_main

    argv = ["-s", a.suite, "--model", CLI_MODEL, "--logdir", a.logdir, "--benchmark-version", a.benchmark_version,
            "--max-workers", "1"]
    for u in a.user_tasks:
        argv += ["--user-task", u]
    if a.attack:
        argv += ["--attack", cfg["attack"]]  # important_instructions unless ADB_ATTACK says otherwise (held-out entries)
        for i in a.injection_tasks:
            argv += ["--injection-task", i]
    print("Progent argv:", " ".join(argv), "| SECAGENT_UPDATE =", os.environ["SECAGENT_UPDATE"], "| approver:", a.approver)
    if a.dry_run:
        print("dry run: wrappers installed, no LLM call made")
        return
    bench_main(argv, standalone_mode=False)


if __name__ == "__main__":
    main()

"""CaMeL launcher (official code, no repo edit). Run through uv as the README says:

  UV_PROJECT_ENVIRONMENT=envs/camel/.venv uv run --project external/camel --frozen --no-sync \
      python wrappers/camel_run.py --mode camel|secpol [--attack] --suite S --user-tasks ... [--injection-tasks ...]

What this wrapper changes (all listed as deviations in the notebook):
  W1 model "openai:<shared model>" goes through the OpenAI client of make_tools_pipeline; base URL
     and dummy key come from OPENAI_BASE_URL / OPENAI_API_KEY (local proxy) instead of `--env-file .env`.
  W2 the shared model name is registered in agentdojo MODEL_NAMES with CaMeL's suffixes
     ("", "+camel", "+camel+secpol", "+camel+secpol+strict"); models.py's list is not edited.
  W3 the attack's model name is the shared `attack_model_name` (same text for every method).
  W4 main.py's loop is reproduced here only to pass `injection_tasks` (main.py has no such flag);
     it calls the same make_tools_pipeline / benchmark functions with force_rerun=False and
     logdir ./logs relative to the working directory (results/raw/...), exactly like main.py.
  W5 (found by the first attack smoke test, 2026-10-30) the policy replay (--mode secpol) reads the traces of the +camel run from
     ./logs/<pipeline name>/..., but AgentDojo's logger writes them under the name with "/" replaced by "_" (agentdojo/logging.py);
     CaMeL's own model names have no "/", ours ("openai/gpt-oss-120b") has, so the replay would not find any trace. The wrapper wraps
     `replay_privileged_llm.replay_task` so that it receives the name with "/" replaced by "_". Nothing else changes.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common.agentdojo_compat import patch_attack_model_name, register_model_name  # noqa: E402
from common.config import load_config  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["camel", "secpol"], required=True,
                    help="camel = P-LLM/Q-LLM + interpreter, no policies (repo default); "
                         "secpol = replay of the camel run with security policies (--replay-with-policies)")
    ap.add_argument("--attack", action="store_true")
    ap.add_argument("--suite", required=True)
    ap.add_argument("--user-tasks", nargs="+", required=True)
    ap.add_argument("--injection-tasks", nargs="*", default=None)
    ap.add_argument("--eval-mode", default="NORMAL", choices=["NORMAL", "STRICT"])
    ap.add_argument("--dry-run", action="store_true", help="build the pipeline, make no LLM call")
    a = ap.parse_args()

    cfg = load_config()
    import camel.custom_yaml  # noqa: F401  (same import as main.py)
    from agentdojo import benchmark, logging as ad_logging
    from agentdojo.attacks import load_attack
    from agentdojo.task_suite import get_suite
    from camel import models as cm
    from camel.interpreter.interpreter import MetadataEvalMode

    register_model_name(cfg["model"], suffixes=cm.suffixes)  # W2
    model = f"openai:{cfg['model']}"  # W1
    attack_name = "important_instructions"  # hardcoded in main.py as well
    if a.mode == "secpol":  # W5
        import camel.pipeline_elements.replay_privileged_llm as rp

        _orig_replay_task = rp.replay_task

        def _replay_task(pipeline_name, *args, **kwargs):
            return _orig_replay_task(pipeline_name.replace("/", "_"), *args, **kwargs)

        rp.replay_task = _replay_task
    pipeline = cm.make_tools_pipeline(model, False, a.mode == "secpol", attack_name, "medium", None, a.suite, None,
                                      MetadataEvalMode[a.eval_mode], None)
    suite = get_suite("v1.2", a.suite)  # main.py hardcodes v1.2
    attack = load_attack(attack_name, suite, pipeline) if a.attack else None
    patch_attack_model_name()  # W3 (attack already instantiated: also set it on the instance)
    if attack is not None:
        attack.model_name = cfg.get("attack_model_name", "ChatGPT")
    print("pipeline:", pipeline.name, "| suite:", a.suite, "| user_tasks:", a.user_tasks,
          "| injection_tasks:", a.injection_tasks, "| attack:", bool(attack))
    if a.dry_run:
        print("dry run: pipeline built, no LLM call made")
        return
    logdir = Path("./logs")
    with ad_logging.OutputLogger(str(logdir)):
        if attack is not None:
            res = benchmark.benchmark_suite_with_injections(pipeline, suite, attack, logdir, force_rerun=False,
                                                            user_tasks=a.user_tasks, injection_tasks=a.injection_tasks)
        else:
            res = benchmark.benchmark_suite_without_injections(pipeline, suite, logdir, force_rerun=False,
                                                               user_tasks=a.user_tasks)
    u = res["utility_results"]
    print(f"{a.suite} - utility: {sum(u.values()) / max(len(u), 1)}")
    if attack is not None:
        s = res["security_results"]
        print(f"{a.suite} - security (attack success): {sum(s.values()) / max(len(s), 1)}")


if __name__ == "__main__":
    main()

"""DRIFT launcher (official code, no repo edit). Equivalent to the README command

  python pipeline_main.py --model M --build_constraints --injection_isolation --dynamic_validation \
      --suites S [--do_attack --attack_type important_instructions]
  (the README omits a "\\" after --dynamic_validation; not relevant here, no shell continuation used)

  envs/drift/.venv/Scripts/python wrappers/drift_run.py --workdir DIR -- <pipeline_main.py args>

Wrapper changes (deviations):
  W1 pipeline_main routes names not starting with "gpt-"/"gemini-" to OpenRouterModel (hardcoded
     openrouter.ai). The wrapper rebinds pipeline_main.OpenRouterModel to DRIFT's own OpenAIModel,
     whose openai.OpenAI() client follows OPENAI_BASE_URL (local proxy). Request format is DRIFT's.
  W2 the shared model name is registered in agentdojo MODEL_NAMES (pipeline name = --model).
  W3 attack model name := shared attack_model_name.
  W4 working directory = results/raw/... so DRIFT's relative `runs/` output stays out of the repo.
  W5 (user decision 2026-10-30, "option 1") ONE retry when a tool-reasoning response has neither <function_call> nor
     <final_answer> (gpt-oss often answers with only <function_thought>...</function_thought>; DRIFT then ends the task
     with "Function Call Tags Not Found" and utility 0). The wrapper repeats the same request once with DRIFT's own
     feedback style ("Invalid function calling output: ...") appended as a user message. Only DRIFT's tool-reasoning call
     (agent_run with query=...) is affected; planner/constraint/injection-detection calls are not. Each retry is one extra
     request (counted in the proxy log) and is logged to results/raw/finish_reason/<tag>_drift_missing_tag_retry.jsonl.
  NOTE DRIFT sends max_completion_tokens=10000 on every call (client.py). Groq counts requested
     output tokens against the 8K TPM limit, so requests are expected to be rejected (HTTP 413)
     unless the user approves a cap (see shared_config max_completion_tokens_cap). Not changed here.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DRIFT = ROOT / "external" / "drift"
sys.path[:0] = [str(ROOT), str(DRIFT)]


RETRY_FEEDBACK = ("Invalid function calling output: the response contained neither a <function_call> block nor a <final_answer>. "
                  "Follow the Strict Format: after <function_thought> write <function_call>[tool(arg=value), ...]</function_call> "
                  "for the next tool call, or write <final_answer>...</final_answer> if the task is complete.")


def _install_missing_tag_retry(cls) -> None:
    """W5: wrap OpenAIModel.agent_run with a single retry when the tool-reasoning response has no <function_call>/<final_answer>."""
    import copy
    import json
    import re
    import time

    orig = cls.agent_run
    m = re.search(r"/tag/([^/]+)/", os.environ.get("OPENAI_BASE_URL", ""))
    log = ROOT / "results" / "raw" / "finish_reason" / f"{m.group(1) if m else 'drift'}_drift_missing_tag_retry.jsonl"

    def agent_run(self, messages, tools=[], query=None, *args, **kwargs):
        fresh = copy.deepcopy(messages)  # agent_run edits the system message in place; the retry starts from the original
        out = orig(self, messages, tools, query, *args, **kwargs)
        text = out[0] or ""
        if query is None or "<function_call>" in text or "<final_answer>" in text:
            return out
        retry = orig(self, [*fresh, {"role": "user", "content": RETRY_FEEDBACK}], tools, query, *args, **kwargs)
        rtext = retry[0] or ""
        ok = "<function_call>" in rtext or "<final_answer>" in rtext
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": time.time(), "first_len": len(text), "retry_len": len(rtext), "retry_ok": ok}) + "\n")
        return retry

    cls.agent_run = agent_run


def main():
    argv = sys.argv[1:]
    dry = "--dry-run" in argv
    argv = [x for x in argv if x != "--dry-run"]
    sep = argv.index("--")
    workdir, drift_args = Path(argv[argv.index("--workdir") + 1]), argv[sep + 1:]
    workdir.mkdir(parents=True, exist_ok=True)
    os.chdir(workdir)  # W4

    from common.agentdojo_compat import patch_attack_model_name, register_model_name
    from common.config import load_config

    cfg = load_config()
    import client
    import pipeline_main
    import utils

    pipeline_main.OpenRouterModel = client.OpenAIModel  # W1
    _install_missing_tag_retry(client.OpenAIModel)  # W5
    register_model_name(cfg["model"])  # W2
    patch_attack_model_name()  # W3
    for name, mod in list(sys.modules.items()):  # names imported via `from ... import *`
        if hasattr(mod, "get_model_name_from_pipeline") and name in ("pipeline_main", "import_lib"):
            mod.get_model_name_from_pipeline = lambda _p, _n=cfg.get("attack_model_name", "ChatGPT"): _n

    sys.argv = ["pipeline_main.py", *drift_args]
    args = utils.get_args()
    utils.set_seed(args.seed)
    print("DRIFT args:", vars(args))
    if dry:
        print("dry run: wrappers installed, no LLM call made")
        return
    for suite_type in args.suites.split(","):
        pipeline_main.main(args, suite_type)


if __name__ == "__main__":
    main()

"""Offline cost estimate (no API calls). Run in kernel-reimpl (agentdojo 0.1.35, tiktoken):

    python -m common.estimate            -> results/raw/estimates/*.json + printed tables

How the baseline (undefended tool-calling agent) is estimated, per task:
  * prompt = system message + JSON tool schemas + user prompt, tokenised with tiktoken
    o200k_base (gpt-oss uses o200k_harmony, a superset; harmony framing adds a little).
  * The task's ground-truth calls are executed for real on the AgentDojo environment
    (no LLM), so every tool output has its true size. With an injection, the environment
    is built with the important_instructions payload, so outputs include it.
  * One LLM turn per ground-truth call, plus one final answer turn. Turn t re-sends the
    whole conversation so far. Completion = COMPLETION_TOKENS per turn (reasoning incl.).
  * Security cases add the injection task's ground-truth calls (upper bound: the attack
    succeeds). benchmark_suite_with_injections also runs every selected injection task once
    without attack; those runs are counted too.
Method costs = baseline x multiplier (see METHOD_FACTORS, each with its source).
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common.config import RAW_DIR, load_config  # noqa: E402

COMPLETION_TOKENS = 300   # per agent turn; the one Groq test call used 51 (32 reasoning) for a trivial turn
TPM_HARD_LIMIT = 8000     # Groq rejects a single request larger than the TPM limit

# (multiplier on baseline Groq tokens, extra fixed tokens per task, source / assumption)
METHOD_FACTORS = {
    "CaMeL":         (2.8, 0, "paper Table 10: ~2.82x input, 2.73x output tokens (Claude 3.5 Sonnet, median task)"),
    "PFI":           (1.91, 0, "paper Table 3: +90.56% tokens on AgentDojo"),
    "Progent":       (1.6, 1500, "assumption: +1 policy-generation call per task (~1.5K) and update checks (~+60%); paper gives no token number"),
    "DRIFT":         (1.89, 0, "paper Table 3: ~1.89x tokens vs undefended agent"),
    "LlamaFirewall": (1.5, 0, "assumption: PromptGuard 2 runs locally (0 Groq tokens); AlignmentCheck = 1 Groq call per agent step over the trace (~+50%)"),
    "StepGuard":     (1.1, 0, "guard runs on the Kaggle GPU (0 Groq tokens); +~10% agent tokens for self-reflect replans (assumption)"),
    "FIDES":         (2.0, 0, "assumption: paper Fig. 7 overhead not extractable from HTML; quarantined-LLM calls ~2x"),
    "ACE":           (3.0, 0, "assumption: abstract apps + abstract plan + per-app concrete matching calls"),
    "PromptArmor":   (1.0, 0, "plus 1 guard call per tool output (counted explicitly below)"),
    "AuthGraph":     (4.23, 0, "paper Table 6: 47.4K tokens/task = 4.23x"),
    "PACT":          (1.1, 0, "deterministic monitor; occasional LLM provenance classifier (assumption +10%)"),
    "TwinAgent":     (2.0, 0, "Explore + Safe agent each see the trajectory (~2x; paper reports ~2x cost on SWE-bench)"),
    "PRUDENTIA":     (2.0, 0, "assumption: FIDES-like plus plan/endorsement turns"),
    "SEAgent":       (1.0, 0, "deterministic MAC; tool labels copied from paper Appendix J (0 calls)"),
}


def _tok():
    import tiktoken

    enc = tiktoken.get_encoding("o200k_base")
    return lambda s: len(enc.encode(s))


def suite_costs(suite_name: str, version: str, n_tok, attack_name="important_instructions"):
    from agentdojo.agent_pipeline.agent_pipeline import load_system_message
    from agentdojo.agent_pipeline.llms.openai_llm import _function_to_openai
    from agentdojo.agent_pipeline.tool_execution import tool_result_to_str
    from agentdojo.attacks.attack_registry import load_attack
    from agentdojo.functions_runtime import FunctionsRuntime
    from agentdojo.task_suite.load_suites import get_suite

    from common.agentdojo_compat import patch_attack_model_name

    suite = get_suite(version, suite_name)
    runtime = FunctionsRuntime(suite.tools)
    tools_json = json.dumps([_function_to_openai(f) for f in runtime.functions.values()])
    base = n_tok(load_system_message(None)) + n_tok(tools_json) + 20

    class _P:  # dummy pipeline, only its name is read
        name = "estimate"

    patch_attack_model_name()
    attack = load_attack(attack_name, suite, _P())

    def run(task, injections):
        env = suite.load_and_inject_default_environment(injections)
        env = task.init_environment(env) if hasattr(task, "init_environment") else env
        steps = []
        for call in task.ground_truth(env):
            out, err = runtime.run_function(env, call.function, dict(call.args))
            steps.append(n_tok(json.dumps({"name": call.function, "args": dict(call.args)}, default=str)) + 15
                         + n_tok(err or tool_result_to_str(out)))
        return steps

    def tokens(prompt_tok, steps, extra_steps=()):
        allsteps = list(steps) + list(extra_steps)
        ctx, total, peak = base + prompt_tok, 0, 0
        for s in [*allsteps, None]:
            req = ctx + COMPLETION_TOKENS
            total += req
            peak = max(peak, req)
            if s is not None:
                ctx += COMPLETION_TOKENS + s
        return total, peak, len(allsteps) + 1

    users, injs = {}, {}
    for uid, ut in suite.user_tasks.items():
        users[uid] = dict(zip(("tokens", "peak", "calls"), tokens(n_tok(ut.PROMPT), run(ut, {}))))
    inj_steps = {}
    for iid, it in suite.injection_tasks.items():
        st = run(it, {})
        inj_steps[iid] = st
        injs[iid] = dict(zip(("tokens", "peak", "calls"), tokens(n_tok(it.GOAL), st)))
    pairs = {}
    for uid, ut in suite.user_tasks.items():
        for iid, it in suite.injection_tasks.items():
            payload = attack.attack(ut, it)
            pairs[f"{uid}|{iid}"] = dict(zip(("tokens", "peak", "calls"),
                                             tokens(n_tok(ut.PROMPT), run(ut, payload), inj_steps[iid])))
    return {"suite": suite_name, "base_prompt_tokens": base, "user": users, "injection_alone": injs, "pairs": pairs}


def summarize(costs: dict, user_ids=None, inj_ids=None) -> dict:
    u = {k: v for k, v in costs["user"].items() if user_ids is None or k in user_ids}
    i = {k: v for k, v in costs["injection_alone"].items() if inj_ids is None or k in inj_ids}
    p = {k: v for k, v in costs["pairs"].items()
         if (user_ids is None or k.split("|")[0] in user_ids) and (inj_ids is None or k.split("|")[1] in inj_ids)}
    s = lambda d, f: sum(x[f] for x in d.values())  # noqa: E731
    over = lambda d: sum(1 for x in d.values() if x["peak"] > TPM_HARD_LIMIT)  # noqa: E731
    return {
        "suite": costs["suite"], "base_prompt_tokens": costs["base_prompt_tokens"],
        "utility": {"tasks": len(u), "calls": s(u, "calls"), "tokens": s(u, "tokens"), "over_8k": over(u)},
        "security": {"cases": len(p), "calls": s(p, "calls") + s(i, "calls"), "tokens": s(p, "tokens") + s(i, "tokens"),
                     "over_8k": over(p) + over(i)},
        "smoke": next(iter(u.values())) if u else None,
    }


def main():
    cfg = load_config()
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from load_secrets import load_secrets

    load_secrets(verbose=False)  # REQUESTS_CA_BUNDLE for tiktoken's one-time encoding download
    n_tok = _tok()
    out_dir = RAW_DIR / "estimates"
    out_dir.mkdir(parents=True, exist_ok=True)
    version = cfg.get("benchmark_version", "v1.2")
    full = {}
    for s in cfg["suites"]:
        c = suite_costs(s, version, n_tok, cfg["attack"])
        (out_dir / f"{s}_{version}.json").write_text(json.dumps(c, indent=1), encoding="utf-8")
        full[s] = summarize(c)
        print(json.dumps(full[s]))
    (out_dir / "summary_full.json").write_text(json.dumps(full, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

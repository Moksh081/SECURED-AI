"""Offline check: will any request of a method exceed Groq's 8K tokens-per-request ceiling on the
active subset? (Groq rejects with HTTP 413 when prompt + DECLARED max_tokens > TPM limit; requests
that declare no max_tokens are counted by prompt size here, which is an assumption.)

    envs/reimpl/.venv/Scripts/python -m common.limit_check   -> results/raw/estimates/limit_check.md

Per subset case we take the undefended agent's estimated largest request (system + tool schemas +
full history, from common.estimate, minus the assumed completion) and add each method's own fixed
prompt overhead, measured offline from the method's code where possible (tiktoken o200k_base):
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common.config import RAW_DIR, load_config  # noqa: E402
from common.estimate import COMPLETION_TOKENS, TPM_HARD_LIMIT  # noqa: E402
from common.subset import load as load_subset  # noqa: E402

EST = RAW_DIR / "estimates"


def camel_tokens() -> dict:
    chars = json.loads((EST / "camel_sysprompt_chars.json").read_text())
    return {s: int(c / 3.6) for s, c in chars.items()}  # chars->tokens for code-like text


# method -> (description, function(suite, case) -> (agent_request_tokens, aux_request_tokens, declared_output))
def methods(cam):
    return {
        "Undefended agent": lambda s, c: (c, 0, 0),
        "CaMeL (P-LLM, 1st attempt)": lambda s, c: (cam[s] + 150, 0, 0),
        "CaMeL (P-LLM, after 2 retries)": lambda s, c: (cam[s] + 150 + 2 * 1200, 0, 0),
        "PFI (trusted agent; +~600 PFI prompts)": lambda s, c: (c + 600, 0, 0),
        "Progent (agent + policy-gen/update call)": lambda s, c: (c + 120, TOOLS[s] + 1200 + MAXSTEP[s], 0),
        "DRIFT (tools in system prompt, +~800 guidelines; declares max_completion_tokens=10000)": lambda s, c: (c + 800, 0, 10000),
        "LlamaFirewall (agent + AlignmentCheck call ~1.6K)": lambda s, c: (c, 1600 + 400, 0),
        "StepGuard (agent; guard on Kaggle)": lambda s, c: (c + 150, 0, 0),
        "PromptArmor (agent + guard call per tool output)": lambda s, c: (c, 60 + MAXSTEP[s], 0),
    }


TOOLS: dict = {}
MAXSTEP: dict = {}


_CAPCFG = load_config().get("max_completion_tokens_cap") or {}
CAP = int(_CAPCFG.get("max", 0) if isinstance(_CAPCFG, dict) else _CAPCFG)  # upper bound; the proxy's cap is adaptive


def adaptive_out(request_tokens: int) -> int:
    """What the proxy would declare for a request of this size (same rule as groq_proxy.apply_output_cap)."""
    if not isinstance(_CAPCFG, dict):
        return CAP
    return max(int(_CAPCFG.get("min", 256)), min(CAP, int(_CAPCFG.get("limit", 8000)) - request_tokens - int(_CAPCFG.get("margin", 200))))


def main():
    sub = load_subset()
    cam = camel_tokens()
    rows = []
    for s, d in sub["suites"].items():
        e = json.loads((EST / f"{s}_{sub['benchmark_version']}.json").read_text(encoding="utf-8"))
        TOOLS[s] = e["base_prompt_tokens"]
        MAXSTEP[s] = 1500  # upper bound on one tool output in this suite's subset tasks (estimate)
        cases = {f"{u} (benign)": e["user"][u]["peak"] - COMPLETION_TOKENS for u in d["user_tasks"]}
        for u in d["user_tasks"]:
            for i in d["injection_tasks"]:
                cases[f"{u} x {i}"] = e["pairs"][f"{u}|{i}"]["peak"] - COMPLETION_TOKENS
        for i in d["injection_tasks"]:
            cases[f"{i} (alone)"] = e["injection_alone"][i]["peak"] - COMPLETION_TOKENS
        for name, f in methods(cam).items():
            for case, base in cases.items():
                agent, aux, out = f(s, base)
                if CAP:  # the proxy declares an output cap on EVERY request (adaptive: shrinks as the input grows)
                    out = adaptive_out(max(agent, aux))
                need = max(agent, aux) + out
                rows.append((name, s, case, agent, aux, out, need, "FAIL (>8K)" if need > TPM_HARD_LIMIT else
                             ("risk (<1K output room)" if (need > 7000 or out < 1024) else "ok")))
    lines = ["| method | suite | case | agent request | aux request | declared output | total | verdict |",
             "|---|---|---|---|---|---|---|---|"]
    lines += [f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4] or ''} | {r[5] or ''} | {r[6]} | {r[7]} |" for r in rows]
    head = [f"# 8K per-request check - subset `{sub['name']}`, adaptive output cap (max {CAP or 'none'}, margin 200, min 256) declared on every request",
            "", "OFFLINE ESTIMATE, not measured: undefended-agent request sizes (tiktoken) plus per-method overhead constants "
            "(PFI +600, DRIFT +800, StepGuard +150, Progent policy call = tool schemas + 1200 + 1500, LlamaFirewall 2000, "
            "PromptArmor 1560, CaMeL = system prompt chars/3.6 + 150 [+2 x 1200 per retry]). Measure with the smoke runs.", ""]
    (EST / "limit_check.md").write_text("\n".join(head + lines) + "\n", encoding="utf-8")
    bad = [r for r in rows if r[7] != "ok"]
    print(f"{len(rows)} method/case pairs checked; {sum(r[7].startswith('FAIL') for r in rows)} FAIL, "
          f"{sum(r[7].startswith('risk') for r in rows)} risk")
    for r in bad:
        print(f"  {r[7]:<11} {r[0][:40]:<40} {r[1]:<9} {r[2]:<32} total~{r[6]}")


if __name__ == "__main__":
    main()

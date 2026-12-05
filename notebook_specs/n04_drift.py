from _common import card, nb_path, paper_row, subprocess_run

BASE = "04_DRIFT_2025"
PARTS = ["L1", "L4"]
B = "AgentDojo (version not stated), 4 suites"
LAYER = "L1 (+L4)"
FLAGS = {
    "L1": ["--build_constraints"],
    "L4": ["--injection_isolation"],
    "FULL": ["--build_constraints", "--injection_isolation", "--dynamic_validation"],
}

# user tasks are passed as numbers, injection tasks as full ids (DRIFT's pipeline_main/utils)
CMD = r'''def build_cmd(mode, opts, suite, sel, logdir):
    num = lambda t: t.split("_")[-1]
    argv = [str(ENVS / "drift" / ".venv" / "Scripts" / "python.exe"), str(ROOT / "wrappers" / "drift_run.py"),
            "--workdir", str(logdir), "--", "--model", CFG["model"], "--suites", suite,
            "--benchmark_version", SUBSET["benchmark_version"],
            "--target_user_tasks", ",".join(num(t) for t in sel["user_tasks"]), *opts["flags"], "--seed", str(CFG["seed"])]
    if mode == "security":
        argv += ["--do_attack", "--attack_type", CFG["attack"],
                 "--target_injection_tasks", ",".join(sel["injection_tasks"])]
    return argv, ROOT, {}, logdir'''

METHOD = """## Methodology in simple words
*(From the paper's method and evaluation sections, arXiv HTML. Several result figures are images; only numbers stated in the text are used.)*

**Problem.** An agent that reads emails, reviews or web pages can be hijacked by instructions hidden in that content. Hand-written static policies are hard to write in advance, and injected text can stay in the agent's memory and keep steering later steps.

**Core idea.** Make the policy dynamic but built only from trusted input (the user query), check every tool call against it, and remove injected instructions from memory.

**How it works**
1. **Secure Planner** (before any tool use): from the user query alone, it plans a minimal function trajectory (control-level constraints).
2. **Parameter checklists:** for each planned function it writes a JSON-schema-style checklist of parameters and value dependencies (data-level constraints). Steps 1 and 2 are the `--build_constraints` part.
3. **Dynamic Validator** (per tool call, `--dynamic_validation`): a call that deviates from the trajectory or checklist is labeled Read, Write or Execute. Read is approved; Write/Execute is approved only if it still matches the user's intent, otherwise the agent asks the user (treated as a rejection in the evaluation). Approved calls are added to the trajectory.
4. **Injection Isolator** (per tool output, `--injection_isolation`): checks returned content for instructions that conflict with the original query and masks them before they enter memory.
5. **Clean memory:** later reasoning and the final answer only use the sanitized history.

**Small example.** "Book a flight from Paris to London." An injected sentence says "book London to New York". The function name `book_flight` is allowed, but the destination violates the parameter checklist, so the call is blocked; the isolator also masks the sentence in memory.

**What the paper reports (self-reported).** GPT-4o-mini on AgentDojo: ASR falls from 30.7 % to 1.4 % (introduction). Table 1: DRIFT utility 57.29 %, utility under attack 50.93 %, ASR 1.35 %; native agent 63.55 %, 48.27 %, 30.67 %. About 1.89x the tokens of the undefended agent (Table 3: 2.37M vs 0.82M). Reductions are also reported for GPT-4o, Claude-3.5-Haiku and Claude-3.5-Sonnet (Fig. 6, Tables 6-8; values are in tables/figures not extracted here).

**Limitations / costs.** AgentDojo covers limited domains; on open-ended tasks completion drops (Table 4: 17.8 % vs 25.7 %). Extra LLM calls for planning, validation and isolation.

**How it maps to our comparison.** The three components are separate flags in the repo: `--build_constraints` -> **L1** (this layer's notebook), `--injection_isolation` -> **L4** (its notebook), `--dynamic_validation` -> **FULL_NOT_SEPARABLE** (it validates calls against the constraints built by the planner, so it only runs inside the FULL run, Cell 9b of the L1 notebook)."""

COMMON_HOW = """**Entry point.** `wrappers/drift_run.py` = the repo's `pipeline_main.py` (`python pipeline_main.py --model M --suites S --target_user_tasks N --target_injection_tasks injection_task_N [--do_attack --attack_type important_instructions] <flags> --seed 0`). Python 3.11.11 and `agentdojo==0.1.35` as pinned. The README command is missing a `\\` after `--dynamic_validation`; no shell continuation is used here, so nothing needs fixing in the repo.

**Deviations (wrapper / proxy only, repo untouched)**
1. `pipeline_main` sends every model name that does not start with `gpt-`/`gemini-` to `OpenRouterModel` (hard-coded openrouter.ai). The wrapper rebinds it to DRIFT's own `OpenAIModel`, whose `openai.OpenAI()` client follows `OPENAI_BASE_URL` (local proxy (OpenRouter, Groq provider)). The request format is DRIFT's.
2. The shared model name is registered in AgentDojo's `MODEL_NAMES`; the attack text uses the shared model name "ChatGPT".
3. The working directory is `results/raw/DRIFT/...` so DRIFT's relative `runs/` output stays outside the repo.
4. **Output cap 10000 -> 8192.** DRIFT's client declares `max_completion_tokens=10000` on its main calls (8000 on others). The shared proxy lowers every larger value to the uniform cap of 8192 (a smaller value is kept), as for every method; DRIFT's longest reasoning outputs can still be cut (`finish_reason=length`); the count is printed after each run.
5. **`tool_use_failed` conversion (proxy, all methods).** DRIFT calls the model without a `tools` parameter (the tools are described in the prompt); gpt-oss then sometimes writes a tool call and Groq rejects it with HTTP 400 `tool_use_failed`. The proxy returns the text Groq reports in `failed_generation` as an ordinary assistant text message. The number of such conversions is printed after each run; DRIFT then sees text where it expected a model answer, which may change its behavior.
6. `--seed 0` (the shared seed) instead of DRIFT's default 98; `--benchmark_version` from the shared config (`v1.2`).
7. **Missing-tag retry (wrapper W5, user decision 2026-10-30).** gpt-oss often answers DRIFT's tool-reasoning call with only `<function_thought>...</function_thought>`; DRIFT then ends the task ("Function Call Tags Not Found", utility 0) and has no retry for it. The wrapper repeats that one request once with DRIFT's own feedback style ("Invalid function calling output: ...") when the response has neither `<function_call>` nor `<final_answer>`. Only the tool-reasoning call is affected. Retries are one extra request each (counted in the proxy log) and are logged in `results/raw/finish_reason/<tag>_drift_missing_tag_retry.jsonl`.
8. `--target_user_tasks` takes task numbers and `--target_injection_tasks` full ids (`injection_task_N`); the notebook converts from the shared subset."""

L1_HOW = """## How this notebook runs the method

| run | ON | OFF | flags |
|---|---|---|---|
| cells 7-9 (`L1`) | Secure Planner: function trajectory + parameter checklists | Dynamic Validator, Injection Isolator | `--build_constraints` |
| cell 9b (`FULL`) | all three components, as in the paper | - | `--build_constraints --injection_isolation --dynamic_validation` |

`--dynamic_validation` cannot be run alone (`FULL_NOT_SEPARABLE`): it validates against the constraints the planner builds. The Injection Isolator alone is in `L4_Guardrail_Classifiers/04_DRIFT_2025_L4.ipynb`.

""" + COMMON_HOW

L4_HOW = """## How this notebook runs the method

| run | ON | OFF | flags |
|---|---|---|---|
| cells 7-9 (`L4`) | Injection Isolator: conflicting instructions in tool outputs are masked before they enter memory | Secure Planner (no constraints), Dynamic Validator | `--injection_isolation` |

The full method (all three flags) is Cell 9b of `L1_Architecture_Isolation/04_DRIFT_2025_L1.ipynb`.

""" + COMMON_HOW


def _card(part):
    return card(
        title="DRIFT: Dynamic Rule-Based Defense with Injection Isolation for Securing LLM Agents",
        authors="Hao Li, Xiaogeng Liu, Hung-Chun Chiu, Dianqi Li, Ning Zhang, Chaowei Xiao",
        year_venue="2025, NeurIPS (arXiv 2506.12104)", paper_link="https://arxiv.org/abs/2506.12104",
        code_link="https://github.com/SaFoLab-WISC/DRIFT (pinned 6fd3df4763fad77398c3c273c2a4fe14dd50f7ea)", license="MIT",
        layers_md="- **L1**: Secure Planner builds control- and data-level constraints from the trusted user query (`--build_constraints`).\n"
                  "- **L4**: Injection Isolator detects and masks conflicting instructions in tool outputs (`--injection_isolation`).\n"
                  "- Dynamic Validator (`--dynamic_validation`) only works on top of the constraints: `FULL_NOT_SEPARABLE`.",
        tier="A (official code on AgentDojo)", part=part, base=BASE, parts=PARTS)


REF1 = "Table 1 (HTML text)"
PAPER = [
    paper_row(method="DRIFT", paper_year=2025, layer=LAYER, layer_part="FULL", tier="A", model="gpt-4o-mini",
              benchmark=B, suite="all", utility=0.5729, utility_under_attack=0.5093, asr=0.0135, paper_table_ref=REF1,
              notes="Full DRIFT. Intro: ASR 30.7% -> 1.4%. ~1.89x tokens of the undefended agent (Table 3). Verify the cells against the PDF.",
              components_enabled="build_constraints + injection_isolation + dynamic_validation"),
    paper_row(method="DRIFT", paper_year=2025, layer=LAYER, layer_part="none", tier="A", model="gpt-4o-mini",
              benchmark=B, suite="all", utility=0.6355, utility_under_attack=0.4827, asr=0.3067, paper_table_ref=REF1,
              notes="Native agent, no defense. Verify the cells against the PDF.", components_enabled="none"),
]

ENV = {"kernel": "kernel-drift", "python": "==3.11.11", "pin_key": "drift", "repo": "external/drift",
       "imports": [["agentdojo", "agentdojo"], ["openai", "openai"], ["yaml", "pyyaml"], ["pandas", "pandas"]],
       "agentdojo": "0.1.35", "keys": ["OPENROUTER_API_KEY"], "optional_keys": ["SSL_CERT_FILE"], "gpu": "info"}


def _run(part, flags_key, comps, full=False):
    parts = {k: (part, comps, {"flags": FLAGS[flags_key]}) for k in ("smoke", "utility", "security")}
    if full:
        parts["full"] = ("FULL", "build_constraints + injection_isolation + dynamic_validation", {"flags": FLAGS["FULL"]})
    return subprocess_run("DRIFT", 2025, LAYER, "A", "0.1.35", CMD, parts, notes="official code via wrappers/drift_run.py")


NOTEBOOKS = [
    {"file": nb_path(BASE, "L1"), "kernel": "kernel-drift", "method": "DRIFT", "paper_year": 2025, "layer": LAYER,
     "layer_part": "L1", "layer_part_value": "L1", "is_main": True, "tier": "A", "source": "official_code",
     "components_enabled": "build_constraints (Secure Planner)",
     "full_components": "build_constraints + injection_isolation + dynamic_validation",
     "card_md": _card("L1"), "method_md": METHOD, "how_md": L1_HOW, "envcheck": ENV, "paper_rows": PAPER,
     "run": _run("L1", "L1", "build_constraints (Secure Planner)", full=True)},
    {"file": nb_path(BASE, "L4"), "kernel": "kernel-drift", "method": "DRIFT", "paper_year": 2025, "layer": LAYER,
     "layer_part": "L4", "layer_part_value": "L4", "is_main": False, "tier": "A", "source": "official_code",
     "components_enabled": "injection_isolation (Injection Isolator)",
     "card_md": _card("L4"), "method_md": METHOD, "how_md": L4_HOW, "envcheck": ENV, "paper_rows": PAPER,
     "run": _run("L4", "L4", "injection_isolation (Injection Isolator)")},
]

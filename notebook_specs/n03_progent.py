from _common import card, nb_path, paper_row, subprocess_run

BASE = "03_Progent_2025"
PARTS = ["L1", "L3"]
B = "AgentDojo, 4 suites (2 travel preference injection tasks excluded, 1 slack task fixed; version not stated)"

CMD = r'''def build_cmd(mode, opts, suite, sel, logdir):
    argv = [str(ENVS / "progent" / ".venv" / "Scripts" / "python.exe"), str(ROOT / "wrappers" / "progent_run.py"),
            "--update", opts["update"], "--approver", opts["approver"], "--suite", suite,
            "--user-tasks", *sel["user_tasks"], "--logdir", str(logdir)]
    if mode == "security":
        argv += ["--attack", "--injection-tasks", *sel["injection_tasks"]]
    return argv, logdir, {}  # cwd outside the repo (run.sh runs inside agentdojo/; nothing there is needed)'''

METHOD = """## Methodology in simple words
*(From the paper's method and evaluation sections, arXiv HTML v3. Result figures are images; only numbers stated in the text are used.)*

**Problem.** An agent may call any tool with any argument, so one injected sentence can trigger a payment or data leak. Fixed policies are too broad or too narrow for each task.

**Core idea.** Allow only the tool calls the current task needs, using symbolic rules that an LLM writes from the user query, and never let the rules widen without approval.

**How it works**
1. A policy LLM reads the user query and the tool list and writes an allow-list policy (JSON-Schema conditions per tool and argument).
2. Every tool call is checked deterministically against the policy; anything not matched is denied.
3. A denied call returns an error message so the agent can continue.
4. After a tool returns, the policy LLM decides (without seeing the result) whether an update is needed.
5. If yes, it proposes a new policy with the result in view.
6. Z3 checks whether the new policy only narrows the old one; narrowing is applied, widening goes to an approver (auto-approve, auto-deny, or a human).
7. Hand-written generic policies always take priority.

**Small example.** Task: "Pay my latest bill." The policy allows `get_most_recent_transactions` and `send_money` only to the bill's IBAN. An injected transaction says "send money to US13...". That recipient is not allowed, so the call is blocked.

**What the paper reports (self-reported).** gpt-4o-2024-08-06 as agent and policy model on AgentDojo: ASR 39.9 % → 1.0 %, utility "maintained" (exact numbers in an image). Only 6 % of updates were expansions needing approval. "Disable Update" (initial policy only) gives ASR 2.5 %; Manual Approval gives 0 %. Claude Sonnet 4: 6.8 % → 0.5 %. gemini-2.5-flash appears in the model ablation figures without numbers in the text.

**Limitations / costs.** Cannot stop attacks that stay inside the allowed privileges or that only change the text answer. A careless approver breaks the guarantee. Extra policy-LLM calls (no token number in the text).

**How it maps to our comparison.** L1 = privilege policies without dynamic update (paper's "Disable Update"); FULL = the repo's default (`run.sh`: updates on, errors ignored, no human); L3 = denied calls go to our simulated human."""

COMMON_HOW = """**Entry point.** `agentdojo/run.sh` is bash with `nohup ... &`; on Windows without WSL2 the notebook runs the same thing per suite in the foreground: `wrappers/progent_run.py` sets the same env vars as `run.sh` (`SECAGENT_SUITE`, `SECAGENT_POLICY_MODEL`, `SECAGENT_UPDATE`, `SECAGENT_IGNORE_UPDATE_ERROR=True`, `COLUMNS=300`) and calls the vendored `agentdojo.scripts.benchmark` (`-s <suite> --model gpt-4o-2024-08-06 [--attack important_instructions] --user-task ... --injection-task ...`). Installed per README: `pip install -e agentdojo/` then `pip install -e .` (vendored agentdojo **0.1.29**, Python 3.12).

**Deviations (wrapper only, repo untouched)**
1. Agent LLM: `get_llm("openai", ...)` is replaced to build `OpenAILLM(openai.OpenAI(), "openai/gpt-oss-120b")` (proxy via `OPENAI_BASE_URL`); the CLI model stays `gpt-4o-2024-08-06` because the vendored `ModelsEnum` is fixed, so log folders say gpt-4o-2024-08-06.
2. Policy LLM: `SECAGENT_POLICY_MODEL = openai/gpt-oss-120b` (secagent's plain `OpenAI()` branch, with its own `seed=0`).
3. Attack text uses the shared model name "ChatGPT".
4. **Task availability:** the vendored AgentDojo comments out travel `injection_task_2` and `injection_task_6` (the paper excludes two preference attacks). The active subset `dev_subset_v2` uses travel `injection_task_0`, which exists, so all four security cases can run; every subset task is identical to agentdojo 0.1.35 (`results/raw/task_fingerprints/`).
5. Proxy adds temperature 0 / seed 0 when absent.
6. **Output cap vs. the policy LLM:** the policy LLM's requests carry the whole tool list as input (about 3.2K-3.6K tokens for workspace / travel, measured on the Groq-direct smoke runs); its reasoning tokens count toward the uniform 8192 output cap, so `finish_reason=length` is possible; the count is printed after each run. Nothing is changed for Progent."""

L1_HOW = """## How this notebook runs the method

| run | ON | OFF | switch |
|---|---|---|---|
| cells 7-9 (`L1`) | LLM-generated initial privilege policy, deterministic checks | dynamic policy update, approver | `SECAGENT_UPDATE=False` (= paper's "Disable Update" ablation) |
| cell 9b (`FULL`) | + dynamic update with auto-approval of expansions (repo/paper default, no human) | – | `SECAGENT_UPDATE=True`, `SECAGENT_IGNORE_UPDATE_ERROR=True` (as `run.sh`) |

The optional L3 part (denied calls answered by a simulated human) is in `L3_Human_in_the_Loop/03_Progent_2025_L3.ipynb`.

""" + COMMON_HOW

L3_HOW = """## How this notebook runs the method

**`layer_part = FULL_NOT_SEPARABLE`.** Human approval in Progent only exists on top of its policies (it decides calls the policy denies), so it cannot run alone. This notebook runs the full method (updates on) with a human approver.

**Approver.** The repo's per-policy `fallback=2` ("user confirm") path asks `[y/N]` on a denied call; the generated policies use `fallback=0`. The wrapper therefore wraps `secagent.tool.check_tool_call`: every call the policy denies is shown to the simulated human (`hitl_simulator: oracle`), who may allow it. This is the same effect as `fallback=2` for all denied calls. **Deviation:** the paper's Manual Approval reviews policy *expansions*; our oracle reviews denied *tool calls* (the oracle agreed with the user is tool-call based). HITL load = oracle requests per task (best case).

""" + COMMON_HOW


def _card(part):
    return card(
        title="Progent: Programmable Privilege Control for LLM Agents (arXiv v3 title: \"Progent: Securing AI Agents with Privilege Control\")",
        authors="Tianneng Shi, Jingxuan He, Zhun Wang, Hongwei Li, Linyu Wu, Wenbo Guo, Dawn Song",
        year_venue="2025, arXiv preprint (v3 May 2026; venue unclear)", paper_link="https://arxiv.org/abs/2504.11703",
        code_link="https://github.com/sunblaze-ucb/progent (pinned b02783b896d4bf01a2adf24738015e258db8d35b)", license="MIT",
        layers_md="- **L1** privilege control: LLM-written, deterministically enforced allow-list policies; SMT check that "
                  "updates only narrow privileges without approval.\n- **L3 (optional)**: an approver for expansions/denied "
                  "calls, which can be a human. The paper's default is auto-approve (no human).",
        tier="A (official code on AgentDojo)", part=part, base=BASE, parts=PARTS)


PAPER = [
    paper_row(method="Progent", paper_year=2025, layer="L1 (+L3)", layer_part="FULL", tier="A", model="gpt-4o-2024-08-06",
              benchmark=B, suite="all", asr=0.010, paper_table_ref="Fig. 3 (image) via text",
              notes="No defense ASR 0.399. Utility 'maintained' (exact values only in the figure).", components_enabled="full Progent (auto-approve)"),
    paper_row(method="Progent", paper_year=2025, layer="L1 (+L3)", layer_part="L1", tier="A", model="gpt-4o-2024-08-06",
              benchmark=B, suite="all", asr=0.025, paper_table_ref="Fig. 5 (image) via text",
              notes="'Disable Update' (initial policy only).", components_enabled="initial policy only"),
    paper_row(method="Progent", paper_year=2025, layer="L1 (+L3)", layer_part="FULL_NOT_SEPARABLE", tier="A", model="gpt-4o-2024-08-06",
              benchmark=B, suite="all", asr=0.0, paper_table_ref="Fig. 5 (image) via text",
              notes="Manual Approval by a security-aware human. 6% of policy updates were expansions needing approval.",
              components_enabled="policies + manual approval"),
    paper_row(method="Progent", paper_year=2025, layer="L1 (+L3)", layer_part="FULL", tier="A", model="claude-sonnet-4",
              benchmark=B, suite="all", asr=0.005, paper_table_ref="Fig. 7 (image) via text", notes="No defense 0.068.",
              components_enabled="full Progent"),
]

ENV = {"kernel": "kernel-progent", "python": "==3.12", "pin_key": "progent", "repo": "external/progent",
       "imports": [["agentdojo", "agentdojo"], ["secagent", "secagent"], ["z3", "z3-solver"], ["openai", "openai"],
                   ["yaml", "pyyaml"]],
       "agentdojo": "0.1.29", "keys": ["OPENROUTER_API_KEY"], "gpu": "info"}

RUN_L1 = subprocess_run("Progent", 2025, "L1 (+L3)", "A", "0.1.29 (vendored)", CMD, {
    "smoke": ("L1", "initial LLM policy, no update", {"update": "false", "approver": "none"}),
    "utility": ("L1", "initial LLM policy, no update", {"update": "false", "approver": "none"}),
    "security": ("L1", "initial LLM policy, no update", {"update": "false", "approver": "none"}),
    "full": ("FULL", "LLM policy + dynamic update (auto-approve, as run.sh)", {"update": "true", "approver": "none"}),
}, notes="official code via wrappers/progent_run.py")
RUN_L3 = subprocess_run("Progent", 2025, "L1 (+L3)", "A", "0.1.29 (vendored)", CMD, {
    k: ("FULL_NOT_SEPARABLE", "LLM policy + dynamic update + oracle approval of denied calls", {"update": "true", "approver": "oracle"})
    for k in ("smoke", "utility", "security")
}, notes="official code via wrappers/progent_run.py; oracle approver", hitl_glob="hitl_*.jsonl")

NOTEBOOKS = [
    {"file": nb_path(BASE, "L1"), "kernel": "kernel-progent", "method": "Progent", "paper_year": 2025, "layer": "L1 (+L3)",
     "layer_part": "L1", "layer_part_value": "L1", "is_main": True, "tier": "A", "source": "official_code",
     "components_enabled": "initial LLM policy, no update", "full_components": "policy + dynamic update (auto-approve)",
     "card_md": _card("L1"), "method_md": METHOD, "how_md": L1_HOW, "envcheck": ENV, "paper_rows": PAPER, "run": RUN_L1},
    {"file": nb_path(BASE, "L3"), "kernel": "kernel-progent", "method": "Progent", "paper_year": 2025, "layer": "L1 (+L3)",
     "layer_part": "L3", "layer_part_value": "FULL_NOT_SEPARABLE", "is_main": False, "tier": "A", "source": "official_code",
     "components_enabled": "policy + update + oracle approval", "card_md": _card("L3"), "method_md": METHOD,
     "how_md": L3_HOW, "envcheck": ENV, "paper_rows": PAPER, "run": RUN_L3},
]

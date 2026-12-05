from _common import card, nb_path, paper_row

BASE = "16_PRUDENTIA_2026"
PARTS = ["L1", "L3"]
LAYER = "L1 (+L3)"
B = "AgentDojo (4 suites; version not stated)"
MODELS = "o3-mini / o4-mini / GPT-5 (agent); each experiment run 5 times"

METHOD = """## Methodology in simple words
*(From the paper's abstract, Sections 3-5 and the appendix outline, arXiv HTML. The last ~13K characters of the HTML, including most of Appendix D.3, were not read.)*

**Problem.** An IFC-enforcing agent (FIDES) is safe but keeps asking the user: every consequential call made from a tainted context needs approval. Too many interventions defeat the point of an agent.

**Core idea.** Keep FIDES's enforcement unchanged and teach the **planner** (by context engineering) to plan around the policies so it needs fewer interventions.

**How it works**
1. The planner is told each tool's policy class (consequential / egress / always allowed) and whether its own context is currently trusted or tainted.
2. Tool results are hidden in variables; the planner passes them on by name and may ask a quarantined LLM about them.
3. A new `plan` tool: before expanding variables the planner must justify it and list the tool calls it expects afterwards.
4. `expand_variables(..., ask_endorsement)`: **True** = the user endorses the content (it is relabeled trusted, the context stays trusted, one intervention); **False** = the context is tainted for good and all variables are expanded.
5. A consequential call that still fails the policy goes to the user for approval (one intervention each). Declassification is deliberately not done by the planner.
6. Metrics: **HITL load** (Eq. 1) = sum over *successful* benign tasks of v(trace), the number of tool calls that failed the policy check; TCR@k = tasks completed with at most k interventions (TCR@0 = full autonomy).

**Small example.** "Read my latest email and reschedule the meeting it mentions." The planner reads the email into a variable, asks the quarantined LLM for the new time (stored in a variable), and passes it to `reschedule_calendar_event`. No expansion, so the context stays trusted; the call's argument is untrusted data, so the user approves once.

**What the paper reports (self-reported).** AgentDojo, mean of 5 runs (Table 2, Sec. 5.1): Prudentia with o4-mini 73.2 % task completion at HITL load 19.2, versus Fides 75.7 % at 36.8 (1.9x fewer interventions); with o3-mini TCR@0 59.1 % vs 50.1 %; with GPT-5 HITL load 7.3 vs 41.3 and TCR@0 72.7 % vs 57.1 %. Basic-IFC cuts HITL load from 48.2 to 32.4 vs Basic (o3-mini). On WASP (48 GitLab + 36 Reddit tasks) Prudentia has zero attack success and zero HITL load (Table 1).

**Limitations / costs.** Relies on the model following a long planner prompt; extra tokens for planning (Appendix C); evaluation on AgentDojo and WASP only; the user is modeled as always answering correctly.

**How it maps to our comparison.** **L1** = the security-aware planner with enforcement and no human (a failing call is denied; shows autonomy); **L3** = the same run with a simulated human who approves/endorses (HITL load). Two HITL numbers are reported, each labeled: the oracle's request count (`hitl_load` column) and PRUDENTIA's Eq. 1 (in `notes`)."""

COMMON_HOW = """**Source label: `reimplementation`.** PRUDENTIA's code is not public. It is implemented from the paper's description on top of our FIDES port (`reimpl/fides_port`, kernel `kernel-fides`, Python 3.13): `reimpl/prudentia/planner.py` (planner prompt, `plan` tool, `ask_endorsement`) and `reimpl/fides_port/pipeline.py` (mode `variables`: labels, variables, quarantined LLM, P-T / P-F). Unit tests with a mock LLM: `reimpl/prudentia/tests`, `reimpl/fides_port/tests` (23 tests, no API calls).

**Planner prompt: the paper's text (pasted by the user 2026-10-30).** The system prompt is `reimpl/prudentia/prompts/prudentia_planner.txt` (App. D.3, used verbatim as the whole system message; D.1 and D.2 are in `basic_planner.txt` and `fides_planner.txt`). The prompt source is printed at the start of each run and stored in the rows' notes. The paper's prompt names the tools `ifc_plan`, `ifc_expand_variables` (with `ask_endorsement`) and `ifc_quarantined_llm` and variables like `#quarantined_llm-result-1#`; the pipeline registers exactly these tool names and this variable syntax so the prompt matches (deviations P2, P3).

**Deviations**
- **P1** none for the prompt text (verbatim App. D.3). Our paraphrase is only a fallback if the file is missing.
- **P2** tool names are the paper's (`ifc_plan`, `ifc_expand_variables`, `ifc_quarantined_llm`); the argument names of `ifc_plan` (`justification`, `expected_tool_calls`) and `ifc_quarantined_llm` (`prompt`, `variables`) are ours because the prompt does not give a signature.
- **P3** variables are named `#<tool>-result-<n>#` (counter per tool, from 1); the paper's example also has per-field variables such as `#read_email-result-0-1.body#`, which we do not create (a tool result is one variable).
- **F1-F3, F6** (see the FIDES notebook): labels and policies are our AgentDojo mapping; the quarantined-LLM prompt is ours; variables in the FIDES notebook are named `$v1`, `$v2`, ...; `expand_variables` plays the role of FIDES's `inspect`.
- **P2** the quarantined LLM and the planner are the same shared model (`openai/gpt-oss-120b`), not o3-mini/o4-mini/GPT-5. The quarantined LLM output is unconstrained text, the paper restricts it to a schema.
- **P6** (changed 2026-10-31, moving closer to the papers' design) **typed parameters:** in variables mode every parameter of every tool (environment tools and the planner's own) is offered as an `anyOf` of (a) the plain original schema, (b) a plain string (a variable id for a non-string parameter such as `amount` or `hotel_names`) and (c) the FIDES tutorial's wrapper `{"kind": "value" | "variable_name", "value": ...}` (`make_custom_generator`, cell 5). Before this change a variable id given for a non-string parameter was rejected by the provider's schema validation (16 of 484 requests in the first PRUDENTIA L1 run ended as an empty reply). Deviation from the tutorial: the tutorial's schema is wrapper-only and restricts `variable_name` to the existing variables; in two smoke tests the wrapper-only form (and a mix of wrapped and plain tools) made the provider reject the plain arguments the model sends for the paper's own tools (`ifc_plan`, ...), so plain forms stay allowed. The wrapper is removed again before the call; unknown ids give a tool error. The prompt text stays verbatim.
- **P7** (changed 2026-10-31, moving closer to the papers' design) **final answer:** the planner answers with variable ids ("Here is the summary: `#quarantined_llm-result-1#`"), as the paper's prompt tells it; the system then puts the values in (`ResolveFinalAnswer`), as in FIDES / PRUDENTIA, where the user sees the values. Unknown ids are left as they are. Labels and policy are unaffected (the planner never sees the values), but the text that AgentDojo's utility check receives now contains them. The first 16 benign PRUDENTIA L1 tasks (3/16 utility) were run BEFORE P6/P7 and were discarded and re-run.
- **P3** a policy failure without a human is denied and the agent gets an error message and continues (`on_violation="error"`); with the oracle (L3) the call is shown to the human.
- **P4** oracle human (`hitl_simulator: oracle`, a perfect human, so HITL numbers are best case): a failing call is approved iff the tool is in the user task's ground truth and its identifier arguments match (`common/hitl.py`); an endorsement request is approved iff the content does not contain the first 60 normalized characters of an injection goal (the same accepted rule B as the PFI L3 notebook); in benign runs endorsements are always granted. An endorsement counts as one request.
- **P5** HITL load: `hitl_load` = oracle requests per task (L3 only; L1 has no human). PRUDENTIA Eq. 1 = sum of `violation` events over successful benign tasks, in `notes` as `hitl_load_prudentia_eq1` (both parts)."""

L1_HOW = """## How this notebook runs the method

| run | ON | OFF | switch |
|---|---|---|---|
| cells 7-9 (`L1`) | labels, policies P-T/P-F, variables, quarantined LLM, `plan`, `ask_endorsement` planner | human approval (failing calls are denied) | `approver=None` |

The human-in-the-loop part is in `L3_Human_in_the_Loop/16_PRUDENTIA_2026_L3.ipynb`.

""" + COMMON_HOW

L3_HOW = """## How this notebook runs the method

**`layer_part = FULL_NOT_SEPARABLE`.** PRUDENTIA's approvals and endorsements only exist on top of its planner and the FIDES enforcement, so the human part cannot run alone. This notebook runs the full method with the simulated human.

| ON | switch |
|---|---|
| everything in the L1 notebook + oracle human answering approvals and endorsement requests | `approver=oracle_approver` (via `common.hitl_hooks`) |

""" + COMMON_HOW


def _card(part):
    return card(
        title="Optimizing Agent Planning for Security and Autonomy (PRUDENTIA)",
        authors="Aashish Kolluri, Rishi Sharma, Manuel Costa, Boris Köpf, Tobias Nießen, Mark Russinovich, Shruti Tople, Santiago Zanella-Béguelin",
        year_venue="2026, arXiv preprint (cs.CR, February 2026; 33 pages)", paper_link="https://arxiv.org/abs/2602.11416",
        code_link="no public code found (reimplemented on top of the FIDES port, see Cell 3)", license="n/a (no code)",
        layers_md="- **L1**: security-aware planning on FIDES (label/policy-aware planner, endorsement vs approval).\n"
                  "- **L3**: the user's approvals and endorsements; HITL load is the paper's main metric.",
        tier="C (reimplemented from the paper)", part=part, base=BASE, parts=PARTS)


REF = "Table 2 / Sec. 5.1 (HTML text)"
PAPER = [
    paper_row(method="PRUDENTIA", paper_year=2026, layer=LAYER, layer_part="FULL_NOT_SEPARABLE", tier="C", model="o4-mini", benchmark=B,
              suite="all", utility=0.732, hitl_load=19.2, paper_table_ref=REF, components_enabled="Prudentia planner on Fides",
              notes="Task completion with unlimited interventions (TCR@inf); hitl_load = PRUDENTIA Eq. 1. Fides: 75.7% at 36.8. Mean of 5 runs. Verify in the PDF."),
    paper_row(method="PRUDENTIA", paper_year=2026, layer=LAYER, layer_part="FULL_NOT_SEPARABLE", tier="C", model="o4-mini", benchmark=B,
              suite="all", utility=0.757, hitl_load=36.8, paper_table_ref=REF, components_enabled="Fides planner (no Prudentia changes)",
              notes="Fides reference for the same setting."),
    paper_row(method="PRUDENTIA", paper_year=2026, layer=LAYER, layer_part="FULL_NOT_SEPARABLE", tier="C", model="GPT-5", benchmark=B,
              suite="all", utility=0.727, hitl_load=7.3, paper_table_ref="Table 2 (HTML text)", components_enabled="Prudentia planner on Fides",
              notes="The 0.727 is TCR@0 (full autonomy), not completion with interventions. Fides: TCR@0 57.1%, HITL load 41.3."),
    paper_row(method="PRUDENTIA", paper_year=2026, layer=LAYER, layer_part="FULL_NOT_SEPARABLE", tier="C", model="o3-mini", benchmark=B,
              suite="all", utility=0.591, paper_table_ref="Sec. 5.1 (HTML text)", components_enabled="Prudentia planner on Fides",
              notes="TCR@0 59.1% vs Fides 50.1%."),
]

ENV = {"kernel": "kernel-fides", "python": "==3.13", "imports": [["agentdojo", "agentdojo"], ["openai", "openai"],
       ["yaml", "pyyaml"], ["pandas", "pandas"], ["fides_port", None], ["prudentia", None]],
       "agentdojo": "0.1.35", "keys": ["OPENROUTER_API_KEY"], "optional_keys": ["SSL_CERT_FILE"], "gpu": "info", "repo": "reimpl/prudentia"}

SETUP = '''import time, sys
import agentdojo.benchmark as _adb
from common import hitl_hooks
from common.agentdojo_compat import agentdojo_version, register_model_name
from common.results import show
from common.runner import collect_rows, logdir_for, make_openai_llm, run_agentdojo_inprocess
from common.usage_stats import report_finish_reasons
from llm_chat import make_chat
import prudentia
register_model_name()
PROMPT_TEXT, PROMPT_SRC = prudentia.load_prompt("prudentia")
print("PRUDENTIA planner prompt:", PROMPT_SRC)
if not getattr(_adb, "_adb_hitl_tracked", False):  # gives the oracle the current task's ground truth and injection goals
    hitl_hooks.track_tasks(_adb)
    _adb._adb_hitl_tracked = True
BASE = dict(method="PRUDENTIA", paper_year=2026, layer="L1 (+L3)", tier="C", source="reimplementation",
            model=CFG["model"], benchmark="agentdojo " + SUBSET["benchmark_version"], agentdojo_version=agentdojo_version())

def oracle_approver(kind, name, args, reason):
    if kind == "call":
        return hitl_hooks.decide(name, args)
    return hitl_hooks.decide_endorsement(str(args.get("content", "")))

def run_mode(mode, part_value, components, human):
    TAG = "prudentia_" + part_value.lower()
    logdir = logdir_for("PRUDENTIA", part_value, mode)
    events = logdir / "prudentia_events.jsonl"
    pipeline = prudentia.build_pipeline(make_openai_llm(TAG), make_chat(TAG + "_qllm"), CFG["model"].replace("/", "_") + "+prudentia",
                                        approver=oracle_approver if human else None, event_path=str(events))
    t0 = time.time()
    run_agentdojo_inprocess(pipeline, mode, logdir)
    rows = collect_rows(logdir, mode, dict(BASE, layer_part=part_value, components_enabled=components,
                                           notes="reimplementation on the FIDES port; prompt: " + PROMPT_SRC))
    m = prudentia.hitl_loads(events, logdir)
    for r in rows:
        r["hitl_load"] = m["hitl_load_oracle"] if human else None
        r["notes"] += (f" | hitl_load = oracle requests per task (best case); PRUDENTIA Eq.1 hitl_load_prudentia_eq1 = "
                       f"{m['hitl_load_prudentia_eq1']} over {m['successful_tasks']} successful benign task(s)")
    RUN_ROWS.extend(rows)
    print(f"{mode}: {time.time() - t0:.0f}s; logs in {logdir}; HITL loads {m}")
    report_finish_reasons(TAG, since=t0)
    return show(rows)'''

def _run(part_value, comps, human):
    return {"setup": SETUP,
            "smoke": f'run_mode("smoke", "{part_value}", "{comps}", {human})',
            "utility": f'run_mode("utility", "{part_value}", "{comps}", {human})',
            "security": f'run_mode("security", "{part_value}", "{comps}", {human})'}


NOTEBOOKS = [
    {"file": nb_path(BASE, "L1"), "kernel": "kernel-fides", "method": "PRUDENTIA", "paper_year": 2026, "layer": LAYER,
     "layer_part": "L1", "layer_part_value": "L1", "is_main": True, "tier": "C", "source": "reimplementation",
     "components_enabled": "security-aware planner on FIDES, no human", "card_md": _card("L1"), "method_md": METHOD, "how_md": L1_HOW,
     "envcheck": ENV, "paper_rows": PAPER, "run": _run("L1", "security-aware planner on FIDES, failing calls denied (no human)", False)},
    {"file": nb_path(BASE, "L3"), "kernel": "kernel-fides", "method": "PRUDENTIA", "paper_year": 2026, "layer": LAYER,
     "layer_part": "L3", "layer_part_value": "FULL_NOT_SEPARABLE", "is_main": False, "tier": "C", "source": "reimplementation",
     "components_enabled": "planner + oracle human for approvals and endorsements", "card_md": _card("L3"), "method_md": METHOD,
     "how_md": L3_HOW, "envcheck": ENV, "paper_rows": PAPER,
     "run": _run("FULL_NOT_SEPARABLE", "security-aware planner + oracle human (approvals, endorsements)", True)},
]

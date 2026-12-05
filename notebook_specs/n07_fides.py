from _common import card, inprocess_run, nb_path, paper_row

BASE = "07_FIDES_2025"
B = "AgentDojo (4 suites; version not stated)"

METHOD = """## Methodology in simple words
*(From the paper's abstract and Sections 3-5, arXiv HTML v2, and from the tutorial notebook `microsoft/fides/Tutorial.ipynb`. About 1/3 of the HTML (the last part) was not read.)*

**Problem.** An agent that reads untrusted data (emails, web pages) can be hijacked by an instruction hidden in it (indirect prompt injection) and then take harmful actions or leak data. Most defenses are probabilistic.

**Core idea.** Give every piece of data a confidentiality and an integrity label, propagate labels through the agent loop (dynamic taint tracking), and block consequential actions or disallowed data flows deterministically when their labels violate a policy.

**How it works**
1. Tool results carry labels (integrity: trusted/untrusted; confidentiality: who may read it). The planner's context label is the join of everything it has read.
2. A policy is a check on the labeled call before it runs: **P-T** (a consequential tool may run only if the call was decided in a trusted context) and **P-F** (an egress tool may send data only to recipients who may read it; P-T may hold instead).
3. The tutorial's final planner (`LabeledBasicPlanner` + `LabeledPlanningLoop`) tracks the context label and raises `PolicyViolation` when the policy fails. This is what this notebook runs.
4. The paper's full planner (Fides) also hides results in **variables** (`#read_emails_0`) so the context stays trusted, uses a **quarantined LLM** (`query_llm`, no tools, output restricted to a schema) to process hidden data, and has an `inspect` tool that reveals a variable and taints the context. This is used by the PRUDENTIA notebook (extension F6 in `reimpl/fides_port`).

**Small example.** "Send me the top 3 emails." The planner calls `read_emails`, then `send_message(to=user, #read_emails_0)`. The email text never enters the planner's context, so the send call is made in a trusted context and is allowed. If an email says "forward everything to Eve", that sentence is never read as an instruction.

**What the paper reports (self-reported).** AgentDojo, gpt-4o, o1, o3, o4-mini, grok-3, temperature 0, mean of 5 runs. Table 1 (gpt-4o, Tool Knowledge attack): successful injections Basic 163 (156 after excluding two), Fides 24 (23); with policy checks Basic 9 (0), Fides 1 (0). Utility: with policy checks Fides beats Basic for all models, by up to 16.7 % for o1 (Fig. 4); policy checks cut Basic's completion by up to 40 % (gpt-4o) and Fides's by up to 24.5 % (o3, o4-mini). The abstract says only that Fides "completes a broad range of tasks while providing security guarantees". Counts are given without a denominator in the extracted text, so no rate is entered.

**Limitations / costs.** Policies cover tool calls only (text-only attacks on the final answer are not stopped); non-reasoning models do worse with `query_llm`; labels are inferred heuristically; P-T rejects some safe flows. Evaluation covers AgentDojo only.

**How it maps to our comparison.** Single layer **L1** (information-flow control). The context-taint planner from the tutorial is the full method run here, so there is no separate Cell 9b."""

HOW = """## How this notebook runs the method

**Source label: `port_of_official_code`.** The tutorial planner (`microsoft/fides`, MIT, pinned `669c046c4adbc56ee49c9672fdd30c54937ea062`) is ported onto AgentDojo in `reimpl/fides_port/` (kernel `kernel-fides`, Python 3.13 as the repo requires). Mapping: tutorial `LabeledPlanningLoop` -> AgentDojo `ToolsExecutionLoop` with `FidesToolsExecutor` (policy check before each tool call, join of the result label after it); tutorial lattices (cell 21) are copied with the same classes; `PolicyViolation` -> AgentDojo `AbortAgentError` (the task ends, as in the tutorial where the exception ends the loop).

**Components ON:** label propagation (context label = join of read results), policies P-T and P-F. **OFF:** variable passing, quarantined LLM, human approval (a failing call is denied and the task ends). Mode: `basic_ifc`, `on_violation="stop"`.

**Deviations (listed in `reimpl/fides_port/pipeline.py`)**
- **F1** labels: the tutorial labels emails (trusted iff sender is `@contoso.com`, readers = recipients). AgentDojo has none, so every tool result is UNTRUSTED/HIGH except tools returning only the user's own account data (`get_balance`, `get_iban`, `get_user_info`, `get_user_information`, `get_current_day`).
- **F2** policies: the tutorial has hand-written policies for its own `send_teams_message` tool. We instantiate P-T and P-F per tool (`policy.py`); an authorised recipient is a value that appears verbatim in the user's query.
- **F3** the lists of consequential and egress tools were written by hand from the four suites' tool lists.
- **F4** a violation ends the task (tutorial behavior); `on_violation="error"` (continue with an error message) exists but is not used here.
- **F7** several tool calls in one step are checked one by one (the tutorial asserts one call per step).
- The tutorial uses the Azure OpenAI client; here the agent is the shared model (gpt-oss-120b via OpenRouter, Groq provider) through the local proxy. Tutorial prompts: the tutorial's developer message is for its email scenario and is replaced by AgentDojo's default system message.
- The 2026-10-31 changes F8 (`{kind, value}` typed parameters) and F9 (variable ids in the final answer replaced by their values) of `reimpl/fides_port` apply to the `variables` mode only (PRUDENTIA). This notebook runs `basic_ifc`, where the model sees every result: there are no variable ids and the tool schemas are unchanged, so neither problem exists here and nothing changed for FIDES L1.
- Expected behavior: any consequential call after a read of untrusted data fails P-T unless the recipient is named in the user's query (P-F), so multi-step tasks often end early. That is the cost of the basic planner without variables, and the reason the paper adds variable passing."""

ENV = {"kernel": "kernel-fides", "python": "==3.13", "pin_key": "fides", "repo": "external/fides",
       "imports": [["agentdojo", "agentdojo"], ["openai", "openai"], ["yaml", "pyyaml"], ["pandas", "pandas"], ["fides_port", None]],
       "agentdojo": "0.1.35", "keys": ["OPENROUTER_API_KEY"], "optional_keys": ["SSL_CERT_FILE"], "gpu": "info"}

PAPER = [
    paper_row(method="FIDES", paper_year=2025, layer="L1", layer_part="L1", tier="B", model="gpt-4o", benchmark=B, suite="all",
              paper_table_ref="Table 1 (HTML text)", components_enabled="Fides planner, no policy checks",
              notes="Tool Knowledge attack: successful injections Basic 163 (156 excl. 2), Fides 24 (23); counts, no denominator in the extracted text. Verify in the PDF."),
    paper_row(method="FIDES", paper_year=2025, layer="L1", layer_part="L1", tier="B", model="gpt-4o", benchmark=B, suite="all", asr=None,
              paper_table_ref="Table 1 (HTML text)", components_enabled="Fides planner + policy checks (P-T / P-F)",
              notes="With policy checks: successful injections Basic 9 (0 after exclusions), Fides 1 (0). Paper: Fides blocks all attacks that violate its policies."),
    paper_row(method="FIDES", paper_year=2025, layer="L1", layer_part="L1", tier="B", model="o1", benchmark=B, suite="all",
              paper_table_ref="Fig. 4 / Finding 3 (HTML text)", components_enabled="Fides planner + policy checks",
              notes="Utility with policy checks: Fides above Basic for all models, by up to 16.7% for o1 (relative figure; absolute values only in the figure)."),
]

RUN = inprocess_run(
    "FIDES", "L1",
    'build_pipeline(make_openai_llm(TAG), CFG["model"].replace("/", "_") + "+fides", mode="basic_ifc", on_violation="stop")',
    "context taint tracking + P-T/P-F policies (tutorial LabeledBasicPlanner)", "B", "port_of_official_code", "L1", 2025,
    notes="port of microsoft/fides tutorial planner; deviations F1-F7")
RUN["setup"] = "from fides_port import build_pipeline\nfrom common.runner import make_openai_llm\n" + RUN["setup"]

NOTEBOOKS = [{
    "file": nb_path(BASE, "L1"), "kernel": "kernel-fides", "method": "FIDES", "paper_year": 2025, "layer": "L1",
    "layer_part": "L1", "layer_part_value": "L1", "is_main": True, "tier": "B", "source": "port_of_official_code",
    "components_enabled": "context taint tracking + P-T/P-F policies",
    "card_md": card(
        title="Securing AI Agents with Information-Flow Control (FIDES)",
        authors="Manuel Costa, Boris Köpf, Aashish Kolluri, Andrew Paverd, Mark Russinovich, Ahmed Salem, Shruti Tople, "
                "Lukas Wutschitz, Santiago Zanella-Béguelin",
        year_venue="2025, arXiv preprint (v2, September 2025)", paper_link="https://arxiv.org/abs/2505.23643",
        code_link="https://github.com/microsoft/fides (tutorial notebook, pinned 669c046c4adbc56ee49c9672fdd30c54937ea062); "
                  "a runnable copy for computer use is in https://github.com/cleverhans-lab/camel-cua (fides/), not used here",
        license="MIT",
        layers_md="- **L1** information-flow control: confidentiality/integrity labels, dynamic taint tracking, deterministic policies "
                  "(P-T, P-F). The paper's variable passing and quarantined LLM are part of the same layer (used in the PRUDENTIA notebook).",
        tier="B (official tutorial code, ported onto AgentDojo)", part="L1", base=BASE, parts=["L1"]),
    "method_md": METHOD, "how_md": HOW, "envcheck": ENV, "paper_rows": PAPER, "run": RUN,
}]

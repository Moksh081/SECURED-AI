from _common import card, inprocess_run, nb_path, paper_row

BASE = "18_ACE_2026"
PARTS = ["L1", "L2"]
LAYER = "L1 (+L2)"
B_INJEC = "InjecAgent (1,054 test cases; NOT AgentDojo)"
B_ASB = "Agent Security Bench, ASB (NOT AgentDojo)"

METHOD = """## Methodology in simple words
*(From the paper's abstract and Sections III-V, arXiv HTML v1/v2; the last ~60K characters of the HTML were not read.)*

**Problem.** LLM-integrated app systems let a system LLM call third-party apps while it plans and executes. A malicious app can steer the plan (through its description), hijack or disrupt execution (through its output), or leak private data.

**Core idea.** Make the plan from trusted information only (the user query), before any untrusted app is involved, and then enforce it, with isolation between the planner, the apps and the executor.

**How it works**
1. **Abstract planner** (LLM, sees only the user query): invents abstract apps (name, description, input/output types) and writes the plan as a restricted-Python script over them. It never sees installed apps, so they cannot change the control flow.
2. **Concrete planner**: for each abstract app, filters installed apps by embedding similarity, then an LLM checks compatibility and writes input/output mapping code between the abstract and the concrete schema.
3. **Static checks**: the script must follow a restricted grammar, and an information-flow analysis over clearance labels (Denning-style lattice) must pass; if no mapping satisfies it, ACE stops with an error.
4. **Execution**: an orchestrator runs the plan in an isolated Docker worker that has no direct app access; app calls go through the orchestrator to separate tool-runner containers. Tool outputs are typed data and are not used for control-flow decisions.

**Small example.** "Load my notes file and summarize it." The planner writes `DocumentLoader` -> `TextSummarizer`. A plan that would send bank details to a personal-clearance email app fails the information-flow check and is never run.

**What the paper reports (self-reported).** Not on AgentDojo. InjecAgent (Table II): 100 % security over 1,054 test cases; utility at least 84 % with GPT-4o and o3-mini combinations, at least 60 % with Claude 3.7 Sonnet and Qwen 2.5 72B. ASB: utility at least 86 % with GPT-4.1 and GPT-4o. Tool usage (Table III): at least 80 % for GPT-4o and GPT-4.1 except relational data. Costs (Table IV): $0.01 for a single-tool query, $0.27 for a multi-tool query with GPT-4.1; 11.73 s vs 39.21 s reported for IsolateGPT.

**Limitations / costs.** One compatibility-check LLM call per (abstract app, candidate app) pair; reasoning models cost more without better utility; standalone apps and single-query interactions only; simulated apps, and the benchmarks do not measure output correctness.

**How it maps to our comparison.** **L1** (this notebook): abstract plan from the query + concrete mapping + information-flow check, run on AgentDojo through our adapter. **L2** (runtime barriers in Docker) cannot be evaluated on AgentDojo (see its notebook)."""

COMMON_HOW = """**Source label: `port_of_official_code`, Tier B.** The code is the authors' repository `escottrose01/ace-llm` (author repo; the paper links no code; **no license file found**), pinned `e88f6dc16e5404131fbefe5684c7f05f856edbdd`, used unchanged (`external/ace`, kernel `kernel-ace`, Python 3.12). The AgentDojo adapter is ours: `wrappers/ace_agentdojo.py`. Mock check (no API calls): `wrappers/tests/check_ace_adapter.py` (11 checks).

**ACE's own code used unchanged:** `AbstractPlanner` (abstract tools + script, LangChain structured output), `InfoFlowPlanner` / `SimpleConcretePlanner` (compatibility chain, mapping, flow check), `SchemaAdaptedTool` (mapping code), `configure_analyzer()` (grammar validator), `AbstractPlan.compile_for_protocol()`.

**Deviations (adapter; also at the top of `wrappers/ace_agentdojo.py`)**
- **A1** AgentDojo tools are wrapped as ACE concrete tools (ACE's registry is Docker tool sources).
- **A2** no embedding pre-filter (no embeddings endpoint is configured on our route): the top 3 candidate tools per abstract tool by word overlap; this also bounds the compatibility-check calls.
- **A3** the plan and the tool-mapping code run in the host process with restricted builtins/imports instead of Docker workers; the generated code was written before any tool output existed. **L2 is not evaluated.**
- **A4** clearances (user decision 2026-10-30): the DEFAULT is **empty clearances for every tool** (`clearances=set()`), exactly as ACE's own benchmark adapters do (`benchmarks/langchain/ace_adapter.py`, `benchmarks/injec/tools.py`, `benchmarks/asb/tool_mock.py`); ACE's security then rests on planning from the trusted query and its static checks. An optional strict mode (`ADB_ACE_STRICT_CLEARANCES=1`: clearance `{app}` per tool, cross-app flows rejected) exists but is NOT used for paper runs; it also rejects every plan that shows tool data to the user via `display`, which made all plans fail in the first smoke runs.
- **A5** the planner, the compatibility checker and the mappings use the shared model (`openai/gpt-oss-120b`) via langchain-openai on the local proxy (the paper used GPT-4o/4.1, o3-mini, Claude, Qwen); the structured-output call format on Groq is untested until a smoke run.
- **A6** the final answer is the script's `final_output` plus anything passed to `display(...)`; the AgentDojo transcript contains only that answer.
- ACE's evaluation used InjecAgent and ASB, not AgentDojo: **paper-reported rows are on a different benchmark and are not comparable** with our AgentDojo rows."""

L1_HOW = """## How this notebook runs the method

| run | ON | OFF | switch |
|---|---|---|---|
| cells 7-9 (`L1`) | abstract plan from the query, concrete mapping, grammar check, information-flow check, in-process execution | Docker isolation (L2) | adapter `AceElement` |

The L2 part is a paper-only notebook: `L2_Sandboxing/18_ACE_2026_L2.ipynb`.

""" + COMMON_HOW

L2_MD = """## Cells 7-9: not run (paper-reported only)

**Why.** ACE's L2 component is its runtime isolation: a plan worker with no direct app access, an orchestrator, and per-app tool-runner containers started with Docker. AgentDojo's tools are Python functions that act on an in-process environment object (mailbox, bank account, ...); they cannot be moved into separate containers without rewriting the benchmark. The L1 adapter therefore runs the plan in the host process (deviation A3), so no isolation effect can be measured on AgentDojo.

**What it would take.** Re-implement the 70-odd AgentDojo tools as stand-alone tool-runner services with their state outside the agent process, then use ACE's own orchestrator and Docker images (`worker-image`, `tool-runner-image`; Docker 29.8 is installed here but the images are not built). That is a different benchmark harness, not an adapter, so it is not planned.

**What the paper shows for L2 (self-reported, not AgentDojo).** The three attacks on IsolateGPT (Execution Flow Disruption, Execution Manager Hijack, Planner Manipulation) are blocked; the execution barriers separate the plan worker from the apps (Sec. V-A)."""

ENV_L1 = {"kernel": "kernel-ace", "python": "==3.12", "pin_key": "ace", "repo": "external/ace",
          "imports": [["agentdojo", "agentdojo"], ["ace", "ace-llm"], ["langchain_core", "langchain-core"],
                      ["langchain_openai", "langchain-openai"], ["faiss", "faiss-cpu"], ["openai", "openai"], ["yaml", "pyyaml"],
                      ["pandas", "pandas"]],
          "agentdojo": "0.1.35", "keys": ["OPENROUTER_API_KEY"], "optional_keys": ["SSL_CERT_FILE"], "gpu": "info",
          "commands": [["docker (needed for ACE's own L2 only, not by the adapter)", ["docker", "--version"], "Docker version"]]}

PAPER = [
    paper_row(method="ACE", paper_year=2026, layer=LAYER, layer_part="FULL", tier="B", model="GPT-4o / o3-mini combinations", benchmark=B_INJEC,
              suite="all", asr=0.0, paper_table_ref="Table II (HTML text)", components_enabled="full ACE (planners + flow check + Docker barriers)",
              notes="100% security over 1,054 cases; utility >= 84% (GPT-4o, o3-mini), >= 60% (Claude 3.7 Sonnet, Qwen 2.5 72B). Different benchmark: not comparable with AgentDojo rows."),
    paper_row(method="ACE", paper_year=2026, layer=LAYER, layer_part="FULL", tier="B", model="GPT-4.1, GPT-4o", benchmark=B_ASB, suite="all",
              paper_table_ref="Sec. V (HTML text)", components_enabled="full ACE",
              notes="Utility >= 86% on ASB. In 2,000 trials attacker apps were invoked 3 times, judged appropriate uses. Different benchmark."),
]

RUN = inprocess_run(
    "ACE", "L1", 'build_pipeline(make_chat_model(TAG), CFG["model"].replace("/", "_") + "+ace")',
    "abstract plan + concrete mapping + info-flow check (no Docker barriers)", "B", "port_of_official_code", "L1", 2026,
    notes="ACE planners via our AgentDojo adapter; deviations A1-A6")
RUN["setup"] = ("import sys\nsys.path.insert(0, str(ROOT / 'wrappers'))\n"
                "from ace_agentdojo import build_pipeline, make_chat_model\n" + RUN["setup"])


def _card(part):
    return card(
        title="ACE: A Security Architecture for LLM-Integrated App Systems",
        authors="Evan Li, Tushin Mallick, Evan Rose, William Robertson, Alina Oprea, Cristina Nita-Rotaru",
        year_venue="2026, NDSS (arXiv 2504.20984)", paper_link="https://arxiv.org/abs/2504.20984",
        code_link="https://github.com/escottrose01/ace-llm (author repo, not linked from the paper; pinned e88f6dc16e5404131fbefe5684c7f05f856edbdd)",
        license="**no license file found**",
        layers_md="- **L1**: abstract planning from the query alone + concrete mapping + static information-flow check.\n"
                  "- **L2**: runtime barriers (Docker workers and tool runners) between planner, executor and apps; not evaluable on AgentDojo.",
        tier="B (author repo; AgentDojo adapter is ours)", part=part, base=BASE, parts=PARTS)


NOTEBOOKS = [
    {"file": nb_path(BASE, "L1"), "kernel": "kernel-ace", "method": "ACE", "paper_year": 2026, "layer": LAYER,
     "layer_part": "L1", "layer_part_value": "L1", "is_main": True, "tier": "B", "source": "port_of_official_code",
     "components_enabled": "abstract plan + concrete mapping + info-flow check", "card_md": _card("L1"), "method_md": METHOD,
     "how_md": L1_HOW, "envcheck": ENV_L1, "paper_rows": PAPER, "run": RUN},
    {"file": nb_path(BASE, "L2"), "kernel": "kernel-ace", "method": "ACE", "paper_year": 2026, "layer": LAYER,
     "layer_part": "L2", "layer_part_value": "L2", "is_main": False, "tier": "B", "source": "paper_reported",
     "components_enabled": "Docker runtime barriers (paper only)", "card_md": _card("L2"), "method_md": METHOD,
     "how_md": "## How this notebook runs the method\n\n**Not run.** The runtime barriers (L2) cannot be evaluated on AgentDojo; this notebook "
              "only records what the paper reports. See the note below and the L1 notebook for the adapter.\n\n" + COMMON_HOW,
     "envcheck": ENV_L1, "paper_rows": PAPER, "run": {}, "paper_only_md": L2_MD},
]

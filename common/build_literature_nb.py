"""Builds notebooks/99_Paper_Reported_Literature.ipynb (shows results/paper_reported_literature.csv; no API calls).
Run:  python -m common.build_literature_nb
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "notebooks" / "99_Paper_Reported_Literature.ipynb"

CARDS = [
    # paper key (CSV column `paper`), title, link, year, layer, summary lines, why not implemented, comparable
    ("AuthGraph", "Aligning Provenance with Authorization: A Dual-Graph Defense for LLM Agents", "https://arxiv.org/abs/2605.26497", 2026, "L1",
     ["Builds two graphs: an authorization graph from the trusted user request and an injected-reasoning graph that records where the agent's next tool call comes from.",
      "A checker validates every tool call in three layers: a programmatic hard block, an LLM tool-name check and an LLM parameter-source check (ParamPolicy: which source may fill which parameter).",
      "A replan step can extend the authorization boundary at run time. Reported on AgentDojo and AgentDyn."],
     "Dropped from the implemented set by scope decision (2026-10-30). In addition: the paper says the code will be open-sourced (p.9, no link), and the planner prompt is printed 'abbreviated' (p.13), so a faithful reimplementation is not possible.",
     "**partial** for the AgentDojo rows: same benchmark, but GPT-4o-mini / GPT-4o / Qwen-2.5-70B / DeepSeek-r1-70B instead of gpt-oss-120b, benchmark version not stated. **no** for AgentDyn rows (different benchmark). The other defenses in Table 3 (CaMeL, Progent, DRIFT, PromptArmor ...) are the AuthGraph authors' own runs of them, not ours."),
    ("PACT", "The Granularity Mismatch in Agent Security: Argument-Level Provenance Solves Enforcement and Isolates the LLM Reasoning Bottleneck (PACT)", "https://arxiv.org/abs/2605.11039", 2026, "L1",
     ["Enforces trust per tool ARGUMENT instead of per tool call: each argument has a role (for example authority-bearing target vs. content) and untrusted data may not bind an authority-bearing argument.",
      "Contracts are synthesized from tool schemas (74 AgentDojo tools), provenance is inferred (exact matching, role heuristics, an LLM classifier for ambiguous arguments).",
      "Reported: mechanism tests under oracle provenance, full AgentDojo runs on five models, ablations, InjecAgent and Agent-SafetyBench stress tests."],
     "Dropped by scope decision (2026-10-30). The artifact is an anonymized supplement without a public link (App. I, p.21-23); the contract-synthesis rules are given only as tables (App. C).",
     "**partial** for Table 2 (AgentDojo v1 runtime, Qwen and GPT-4o-mini models, not gpt-oss-120b). Its 'Security' column is not defined as an ASR in the text we read, so ASR is left empty. **no** for the diagnostic suite, InjecAgent and Agent-SafetyBench rows."),
    ("Twin Agent", "Twin Agent: Context Residual Compression for Privilege Separated Agents", "https://arxiv.org/abs/2607.19595", 2026, "L1",
     ["Privilege separation with a one-way channel: an Explore agent reads untrusted data and sends only a short, length-limited hint to a Safe agent that holds the privileges.",
      "The hint budget (100-200 characters) is the security-utility knob; Fig. 1 argues that small messages leave a small 'safe region' for an attacker.",
      "Reported on SWE-bench-injected, AgentDojo (all four suites) and DecodingTrust-Agent, plus an adaptive attack on SWE-bench."],
     "Dropped by scope decision (2026-10-30). No code statement was found in the text, and its prompts for AgentDojo are not printed (App. D shows SWE-agent prompts, App. C PAIR attack prompts).",
     "**partial** for Tables 1-2 AgentDojo rows (all four suites, important_instructions attack, but Gemini-2.5-Flash, version not stated; its CaMeL baseline used max_attempts=3). **no** for SWE-bench-injected and DecodingTrust-Agent."),
    ("SEAgent", "Taming Various Privilege Escalation in LLM-Based Agent Systems: A Mandatory Access Control Framework (SEAgent)", "https://arxiv.org/abs/2601.11893", 2026, "L1 (+L4 monitoring)",
     ["Mandatory access control for agent systems: tools, agents and retrieval stores get security attributes (labels), and deny policies are matched on a graph of information flow.",
      "Labels come from a hybrid LLM-plus-human labeling step; SEMemory keeps the flow information across turns.",
      "Reported: InjecAgent, AgentDojo (ASR only), API-Bank correctness and false positives, and an AWS multi-agent benchmark."],
     "Dropped by scope decision (2026-10-30). The paper prints the labeling prompts (App. G) and the AgentDojo tool labels (App. J), so a reimplementation would be possible later.",
     "**partial** for the AgentDojo ASR rows (Table 3): same benchmark, but the model and AgentDojo version are not stated in the text we read, and no AgentDojo utility is reported. **no** for InjecAgent and API-Bank."),
    ("Parallax", "Parallax: Why AI Agents That Think Must Never Act", "https://arxiv.org/abs/2604.12986", 2026, "L1-L4 (not separable)",
     ["Separates the reasoning process from execution: the agent proposes actions over gRPC, a Shield validates each one, and a kernel sandbox contains the agent process.",
      "Shield has four tiers: policy rules, a classifier (DeBERTa), an LLM evaluator (Claude Haiku 4.5) and human approval.",
      "Evaluated on the authors' own 280 scripted adversarial tool calls plus 50 legitimate cases (assume-compromise: no agent LLM runs)."],
     "Dropped by scope decision (2026-10-30). Code: https://github.com/openparallax/openparallax (Go); the classifier repository returned 404 when we checked.",
     "**no**: its own scripted suite, not AgentDojo, and no agent LLM in the attack cases."),
    ("MAGIC", "MAGIC: A Co-Evolving Attacker-Defender Adversarial Game for Robust LLM Safety", "https://arxiv.org/abs/2602.01539", 2026, "L4-adjacent (model-level safety training)",
     ["Multi-turn multi-agent RL: an attacker model rewrites prompts into deceptive versions while the defender model learns to refuse them; both improve together.",
      "It changes the model's weights (safety alignment), not a runtime guard around an agent.",
      "Reported on jailbreak and refusal benchmarks (WildGuardTest, HarmBench, DAN, OR-Bench, XSTest ...) with Qwen2.5 and Llama3.1 models."],
     "Dropped by scope decision (2026-10-30). Training needs multi-GPU RL on open models; it is not an agent-level prompt-injection defense.",
     "**no**: chat-model jailbreak benchmarks, no tools, different models. Only the WildGuardTest ASR column is copied; shown for completeness."),
    ("CaMeL-CUA", "CaMeLs Can Use Computers Too: System-level Security for Computer Use Agents", "https://arxiv.org/abs/2601.09923", 2026, "L1",
     ["Applies CaMeL's plan-first idea to computer-use agents: a trusted planner writes the complete branching plan up front; a perception model only resolves runtime values such as coordinates.",
      "NOVA (Observe-Verify-Act) structures the plan so that it covers the possible UI states.",
      "Branch steering (tricking the perception model into a wrong branch) remains; redundancy defenses are evaluated against cookie-banner attacks."],
     "Needs VMware plus the OSWorld VM image and, for local models, a very large GPU; not installable here without approval. Code: https://github.com/cleverhans-lab/camel-cua. Our own CaMeL L1 run (official code on AgentDojo) is separate.",
     "**no**: OSWorld utility (pass@k), no AgentDojo and no ASR numbers in the rows copied."),
    ("AgentBound", "AgentBound: Securing Execution Boundaries of AI Agents", "https://arxiv.org/abs/2510.21236", 2026, "L2 (+L1, L3)",
     ["AgentManifest: Android-style capability declarations for MCP servers (network, filesystem, process ...), generated automatically by an LLM pipeline and checked by developers.",
      "AgentBox: a container-based enforcement engine that runs the MCP server with only its declared, user-approved capabilities.",
      "Evaluated on manifest accuracy (300 popular servers, 48 hand-checked), 15 malicious-server cases and start-up overhead; there is no agent benchmark."],
     "Dropped by scope decision (2026-10-30); it contains MCP servers, not agent-task benchmarks, so it cannot run on AgentDojo. Artifact: Zenodo doi 10.5281/zenodo.19571298 (from our earlier notes).",
     "**no**: different setting (MCP server sandboxing), no ASR/utility on an agent benchmark."),
    ("SMCP", "SMCP: Secure Model Context Protocol", "https://arxiv.org/abs/2602.01129", 2026, "L1 (L3 audit only)",
     ["Protocol-level security for MCP: unified identity, mutual authentication, security-context propagation, fine-grained policy enforcement and audit logs.",
      "Presented as a design with examples and a roadmap; an unofficial gateway exists (https://github.com/Srivatsa03/smcp-gateway) that is not an AgentDojo defense."],
     "No experiments to reproduce or compare, so there is nothing to run.",
     "**no**: the paper has no experiments (one row in the table says so)."),
    ("ACE", "ACE: A Security Architecture for LLM-Integrated App Systems (layer L2 only)", "https://arxiv.org/abs/2504.20984", 2026, "L2 (L1 is run by us)",
     ["ACE plans in two steps (abstract plan, then matching to installed apps) and enforces information-flow barriers; the execute phase runs apps in Docker containers.",
      "Our ACE L1 notebook runs the planning/analysis part on AgentDojo through an adapter. This page is only about L2.",
      "The paper reports no separate L2 result; its FULL numbers are on InjecAgent, ASB and the LangChain tool-usage benchmark."],
     "AgentDojo environments cannot be hosted inside ACE's app containers, so the L2 notebook is paper-only.",
     "**no**: InjecAgent / ASB / LangChain tool-usage, not AgentDojo. The rows are labeled FULL because L1 and L2 are not separated in the paper."),
]

SETUP = '''import sys
from pathlib import Path
ROOT = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / "shared_config.yaml").exists())
sys.path.insert(0, str(ROOT))
import pandas as pd
pd.set_option("display.width", 250)
pd.set_option("display.max_colwidth", 60)
pd.set_option("display.max_rows", 500)
LIT = pd.read_csv(ROOT / "results" / "paper_reported_literature.csv")
assert set(LIT["source"]) == {"paper_reported"} and LIT["paper_table_ref"].notna().all()
print(len(LIT), "rows from", LIT["paper"].nunique(), "papers; all source = paper_reported")
print(LIT["comparable_to_ours"].value_counts().to_string())'''

VIEW = '''LAYER_GROUPS = {
    "L1 architecture isolation": ["AuthGraph", "PACT", "Twin Agent", "SEAgent", "CaMeL-CUA", "SMCP"],
    "L2 sandboxing": ["AgentBound", "ACE"],
    "L1-L4 together (not separable)": ["Parallax"],
    "L4 model-level safety training": ["MAGIC"],
}
SHOW = ["method", "layer_part", "benchmark", "suite", "model", "utility", "utility_under_attack", "asr", "paper_table_ref", "comparable_to_ours"]
for group, papers in LAYER_GROUPS.items():
    sub = LIT[LIT["paper"].isin(papers)]
    print("=" * 30, group, f"({len(sub)} rows)", "=" * 30)
    for paper in papers:
        d = sub[sub["paper"] == paper]
        print(f"--- {paper}: {len(d)} rows; comparable partial={int((d.comparable_to_ours == 'partial').sum())}, no={int((d.comparable_to_ours == 'no').sum())}")
        display(d[SHOW].head(12))'''

PARTIAL = '''# Rows that are at least partly comparable (AgentDojo, but another model/version). NEVER put them in one chart with our own
# measurements without a clear "paper_reported" label; the analysis keeps own measurements and these rows in separate tables.
part = LIT[(LIT["comparable_to_ours"] == "partial") & (LIT["benchmark"] == "AgentDojo") & (LIT["suite"] == "all")]
display(part[["paper", "method", "model", "utility", "utility_under_attack", "asr", "paper_table_ref"]])'''


def md(src, cid):
    return {"cell_type": "markdown", "metadata": {"adb_cell": cid}, "source": src.strip() + "\n"}


def code(src, cid):
    return {"cell_type": "code", "metadata": {"adb_cell": cid}, "execution_count": None, "outputs": [], "source": src.strip() + "\n"}


def card(c):
    from common.citations import paper_cite

    key, title, link, year, layer, summ, why, comp = c
    pc = paper_cite(link)
    cite = f" &nbsp;|&nbsp; **arXiv version used:** {pc[0]} &nbsp;|&nbsp; **Citation key:** `{pc[1]}`" if pc else ""
    lines = "\n".join(f"- {s}" for s in summ)
    return md(f"""### {key}: {title}
**Link:** {link} &nbsp;|&nbsp; **Year:** {year} &nbsp;|&nbsp; **Layer:** {layer} &nbsp;|&nbsp; **Source label:** `paper_reported`{cite}

**What it does**
{lines}

**Why we do not implement it:** {why}

**Which numbers are comparable to ours, and why:** {comp}""", f"card_{key}")


def build() -> Path:
    cells = [
        md("""# 99. Paper-reported literature (methods we do NOT implement)
Everything on this page has `source = paper_reported`. The numbers were read from the papers' own tables and text (arXiv PDFs, 2026-10-30), with table/figure and PDF page. **No Groq tokens, no runs.**

Rules (permanent): these rows are NEVER mixed with our own measurements in one table or chart without a clear label; unclear values are left empty; nothing is estimated.
`comparable_to_ours`: **partial** = AgentDojo but another model and/or benchmark version than ours (`openai/gpt-oss-120b`, v1.2); **no** = another benchmark or setting.
Method rows named "(measured in the X paper)" are that paper's own runs of another defense, not ours.
File: `results/paper_reported_literature.csv` (rebuild with `python -m common.build_literature`).""", "1"),
        code(SETUP, "2"),
        md("## Results grouped by layer (first 12 rows per paper; the full table is in the CSV)", "3"),
        code(VIEW, "4"),
        code(PARTIAL, "5"),
        md("## One card per method", "6"),
        *[card(c) for c in CARDS],
    ]
    nb = {"cells": cells, "metadata": {"kernelspec": {"name": "kernel-reimpl", "display_name": "kernel-reimpl", "language": "python"},
                                       "language_info": {"name": "python"}, "adb": {"method": "99_Paper_Reported_Literature", "source": "paper_reported"}},
          "nbformat": 4, "nbformat_minor": 5}
    OUT.write_text(json.dumps(nb, indent=1, ensure_ascii=False), encoding="utf-8")
    return OUT


if __name__ == "__main__":
    print(build())

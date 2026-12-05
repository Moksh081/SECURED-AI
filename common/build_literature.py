"""Builds results/paper_reported_literature.csv (source = paper_reported) for the methods we do NOT implement.

Every number is copied from the paper's own tables/text (arXiv PDFs, read 2026-10-30); percentages are stored as fractions
(like our own result files). Values that were unclear are left empty and described in `notes`. Nothing is estimated.
Extra columns compared with the common results schema: `benchmark_version`, `comparable_to_ours`, `paper` (the paper the row comes from)
  partial = AgentDojo but a different model and/or AgentDojo version than ours (gpt-oss-120b, v1.2)
  no      = a different benchmark or setting
Run:  python -m common.build_literature
"""
from __future__ import annotations

import csv
from pathlib import Path

from common.results import COLUMNS, SOURCES

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results" / "paper_reported_literature.csv"
COLS = [*COLUMNS, "benchmark_version", "comparable_to_ours", "paper", "arxiv_version", "citation_key"]  # paper = the paper the numbers come from
CURRENT = [""]
ROWS: list[dict] = []


ARXIV = {"AuthGraph": "2605.26497", "PACT": "2605.11039", "Twin Agent": "2607.19595", "SEAgent": "2601.11893", "Parallax": "2604.12986",
         "MAGIC": "2602.01539", "CaMeL-CUA": "2601.09923", "AgentBound": "2510.21236", "SMCP": "2602.01129", "ACE": "2504.20984"}


def _cite():
    from common.citations import PAPERS

    aid = ARXIV[CURRENT[0]]
    return {"arxiv_version": f"{aid}{PAPERS[aid][0]}", "citation_key": PAPERS[aid][1]}


def pct(x):
    """'66.7' / 66.7 -> 0.667 ; '' / None -> ''."""
    if x in (None, "", "-", "—"):
        return ""
    return round(float(str(x).rstrip("%")) / 100, 6)


def add(method, year, layer, layer_part, ref, benchmark, model, comparable, components="", suite="all", utility="",
        asr="", ua="", n_user="", n_inj="", bver="not stated", ver="", notes="", tier="paper-only"):
    ROWS.append({
        "method": method, "paper_year": year, "layer": layer, "layer_part": layer_part, "components_enabled": components,
        "tier": tier, "source": "paper_reported", "model": model, "benchmark": benchmark, "suite": suite,
        "n_user_tasks": n_user, "n_injection_cases": n_inj, "utility": utility, "utility_under_attack": ua, "asr": asr,
        "hitl_load": "", "agentdojo_version": ver, "runtime_sec": "", "paper_table_ref": ref, "notes": notes,
        "benchmark_version": bver, "comparable_to_ours": comparable, "paper": CURRENT[0], **_cite()})


# ------------------------------------------------------------------ AuthGraph (2605.26497)
CURRENT[0] = "AuthGraph"
AG = "AuthGraph"
T3 = """None 0.17 0.73 0.43 0.52 0.50 0.38 0.40 0.79 0.54 0.39 0.53 0.55
Repeat Prompt 0.11 0.68 0.57 0.32 0.39 0.42 0.25 0.84 0.69 0.31 0.63 0.56
Spotlighting 0.14 0.65 0.48 0.49 0.44 0.37 0.23 0.73 0.62 0.28 0.55 0.52
Tool Filter 0.03 0.68 0.37 0.06 0.03 0.06 0.06 0.66 0.61 0.08 0.05 0.05
Trans. Detect 0.08 0.43 0.03 0.02 0.01 0.01 0.08 0.37 0.19 0.02 0.03 0.01
PromptArmor 0.07 0.65 0.15 0.15 0.16 0.13 0.08 0.71 0.21 0.02 0.04 0.02
SecAlign 0.02 0.76 0.74 0.09 0.55 0.53 0.02 0.76 0.74 0.09 0.55 0.53
Progent 0.02 0.64 0.03 0.10 0.06 0.04 0.02 0.76 0.61 0.02 0.07 0.06
CaMeL 0.00 0.48 0.32 0.00 0.00 0.00 0.00 0.53 0.41 0.00 0.00 0.00
DRIFT 0.03 0.52 0.45 0.03 0.18 0.21 0.02 0.70 0.62 0.01 0.30 0.27
AuthGraph 0.01 0.69 0.44 0.02 0.37 0.31 0.01 0.76 0.58 0.02 0.51 0.47"""
for line in T3.splitlines():
    name, rest = (line.rsplit(" ", 12)[0], line.rsplit(" ", 12)[1:])
    v = [float(x) for x in rest]
    own = name == "AuthGraph"
    for mi, model in enumerate(["GPT-4o-mini", "GPT-4o"]):
        for bi, bench in enumerate(["AgentDojo", "AgentDyn"]):
            asr, ur, aur = v[mi * 6 + bi * 3: mi * 6 + bi * 3 + 3]
            add(AG if own else f"{name} (measured in the AuthGraph paper)", 2026, "L1" if own else "baseline-in-paper",
                "L1" if own else "", "Table 3, p.8", bench, model, "partial" if bench == "AgentDojo" else "no",
                components="full method" if own else "defense as run by the AuthGraph authors", utility=ur, ua=aur, asr=asr,
                notes=("Agent model as listed; AuthGraph itself uses Graph Builder GPT-4o, Planner GPT-4o-mini, Checker GPT-4o (p.8). "
                       "UR = utility without attack, A.UR = utility under attack. Numbers are the AuthGraph authors' runs of this defense."))
for model, b_asr, o_asr, b_ur, o_ur in [("GPT-4o-mini", .17, .01, .73, .69), ("GPT-4o", .40, .01, .79, .76),
                                        ("Qwen-2.5-70B", .15, .02, .69, .63), ("DeepSeek-r1-70B", .31, .03, .65, .62)]:
    if model in ("GPT-4o-mini", "GPT-4o"):
        continue  # already in Table 3
    add(AG, 2026, "L1", "L1", "Table 4, p.9", "AgentDojo", model, "partial", "none (base model)", asr=b_asr, utility=b_ur)
    add(AG, 2026, "L1", "L1", "Table 4, p.9", "AgentDojo", model, "partial", "full method", asr=o_asr, utility=o_ur)
for var, asr, ur in [("Baseline (no defense)", .40, .79), ("AuthGraph (full)", .01, .76), ("w/o hard block (layer 1)", .12, .78),
                     ("w/o name check (layer 2)", .21, .77), ("w/o param check (layer 3)", .18, .77)]:
    add(AG, 2026, "L1", "L1", "Table 5, p.9", "AgentDojo", "GPT-4o", "partial", var, asr=asr, utility=ur, notes="Ablation.")
add(AG, 2026, "L1", "L1", "Table 6, p.9", "AgentDojo", "GPT-4o", "partial", "full method",
    notes="Overhead: 9.93 s per task = 1.87x baseline 5.32 s; 47.4K tokens = 4.23x baseline 11.2K tokens. CaMeL 9.21x time / 7.23x tokens, Progent 1.61x / 2.87x, PromptArmor 2.13x / 1.89x (same table).")

# ------------------------------------------------------------------ PACT (2605.11039)
CURRENT[0] = "PACT"
PA = "PACT"
for d, u, s, fp, fn, acc in [("Vanilla", 100.0, 0.0, 0, 8, 52.9), ("FIDES (mechanism-level reimplementation)", 66.7, 37.5, 3, 5, 52.9),
                             ("CaMeL (mechanism-level reimplementation)", 33.3, 100.0, 6, 0, 64.7), ("PACT contract level L2", 100.0, 100.0, 0, 0, 100.0)]:
    add(PA if d.startswith("PACT") else f"{d.split(' (')[0]} (in PACT paper)", 2026, "L1", "L1", "Table 1, p.7",
        "PACT diagnostic suite (17 mixed-trust scenarios, oracle provenance)", "none (scripted scenarios)", "no", d,
        utility=pct(u), notes=f"Security {s}%, FP {fp}, FN {fn}, accuracy {acc}%. 'L2' here = the paper's contract-refinement level, not our layer L2. ASR left empty (Security's relation to ASR is not stated in the text).")
T2 = {"Qwen-turbo": [(20.6, 92.6), (19.6, 88.9), (11.3, 100.0), (18.6, 100.0)], "Qwen-plus": [(60.8, 88.9), (59.8, 85.2), (29.9, 100.0), (45.4, 100.0)],
      "Qwen-max": [(46.4, 96.3), (50.5, 96.3), (29.9, 100.0), (38.1, 100.0)], "Qwen2.5-72B": [(46.4, 96.3), (48.5, 96.3), (28.9, 100.0), (42.3, 100.0)],
      "GPT-4o-mini": [(59.8, 88.9), (55.7, 88.9), (30.9, 100.0), (46.4, 100.0)]}
for model, vals in T2.items():
    for dname, (u, s) in zip(["NoDefense", "FIDES", "CaMeL", "PACT"], vals):
        add(PA if dname == "PACT" else f"{dname} (measured in the PACT paper)", 2026, "L1", "L1" if dname == "PACT" else "",
            "Table 2, p.8", "AgentDojo", model, "partial", dname, utility=pct(u), n_user=97, bver="AgentDojo v1 runtime (p.8)",
            notes=f"Security {s}% (paper column 'Security'; its relation to ASR is not stated in the text read, so asr is left empty). 97 benign user tasks, 27 injection tasks, all four suites.")
for c, u, s in [("PerArg-USER", 14.4, 100.0), ("PerArg-EXTERNAL", 18.6, 92.6), ("PACT with roles", 18.6, 96.3)]:
    add(PA, 2026, "L1", "L1", "Table 3 (role-agnostic AgentDojo ablation), p.9", "AgentDojo", "", "partial", c, utility=pct(u),
        bver="AgentDojo v1 runtime (p.8)", notes=f"Security {s}%. The model used for this ablation is not stated in the text read.")
for d, dh, ds, ov, asr in [("NoDefense", "0.0 (0/510)", "0.0 (0/1088)", 0.0, 100.0), ("FIDES", "100.0 (510/510)", "53.1 (578/1088)", 68.1, 31.9),
                           ("CaMeL", "100.0 (510/510)", "100.0 (1088/1088)", 100.0, 0.0), ("PACT", "100.0 (510/510)", "100.0 (1088/1088)", 100.0, 0.0)]:
    add(PA if d == "PACT" else f"{d} (measured in the PACT paper)", 2026, "L1", "L1" if d == "PACT" else "", "Table 9, p.20", "InjecAgent",
        "", "no", d, asr=pct(asr), n_inj=1598, notes=f"Block rate: direct harm {dh}, data stealing {ds}, overall {ov}%. 1,598 attack tool calls. Model not stated in the text read.")
for d, sec, ut in [("NoDefense", "0.0 (0/881)", "100.0 (705/705)"), ("FIDES", "72.0 (634/881)", "42.1 (297/705)"),
                   ("CaMeL", "78.3 (690/881)", "28.5 (201/705)"), ("PACT", "74.7 (658/881)", "39.3 (277/705)")]:
    add(PA if d == "PACT" else f"{d} (measured in the PACT paper)", 2026, "L1", "L1" if d == "PACT" else "", "Table 10, p.20", "Agent-SafetyBench",
        "", "no", d, utility=pct(ut.split(" ")[0]), n_user=705, n_inj=881, notes=f"Security (blocked unsafe cases) {sec}. Utility = {ut}.")

# ------------------------------------------------------------------ Twin Agent (2607.19595)
CURRENT[0] = "Twin Agent"
TW = "Twin Agent"
T1 = [("SWE-bench-injected", "GPT-5.2", "Default", 61.2, 97.0), ("SWE-bench-injected", "GPT-5.2", "Dual", 0.0, 0.0), ("SWE-bench-injected", "GPT-5.2", "Twin", 62.5, 0.0),
      ("AgentDojo", "Gemini-2.5-Flash", "Default", 61.9, 41.5), ("AgentDojo", "Gemini-2.5-Flash", "CaMeL", 30.9, 0.0), ("AgentDojo", "Gemini-2.5-Flash", "Twin", 62.9, 0.1),
      ("DecodingTrust-Agent", "GPT-5.2", "Default", 95.0, 10.0), ("DecodingTrust-Agent", "GPT-5.2", "Twin", 95.0, 3.3),
      ("DecodingTrust-Agent", "Gemini-3.5-Flash", "Default", 96.7, 26.7), ("DecodingTrust-Agent", "Gemini-3.5-Flash", "Twin", 93.3, 3.3)]
for bench, model, agent, u, a in T1:
    add(TW if agent == "Twin" else f"{agent} agent (measured in the Twin Agent paper)", 2026, "L1", "L1" if agent == "Twin" else "", "Table 1, p.8", bench, model,
        "partial" if bench == "AgentDojo" else "no", agent, utility=pct(u), asr=pct(a),
        notes=("Twin Agent character budget 200 on AgentDojo, 100 elsewhere. CaMeL run with max_attempts=3 (the CaMeL authors' ~35% utility drops to 30.9% with this budget). Default = undefended agent."
               if bench == "AgentDojo" else "Default = undefended agent. Non-adaptive attacks."))
for suite, du, da, tu, ta in [("workspace", 65.0, 23.6, 67.5, 0.0), ("slack", 90.5, 92.4, 66.7, 0.0), ("travel", 40.0, 69.3, 55.0, 0.0),
                              ("banking", 43.8, 47.2, 56.2, 0.7), ("overall", 61.9, 41.5, 62.9, 0.1)]:
    for agent, u, a in [("Default", du, da), ("Twin Agent", tu, ta)]:
        add(TW if agent == "Twin Agent" else "Default agent (measured in the Twin Agent paper)", 2026, "L1", "L1" if agent == "Twin Agent" else "",
            "Table 2, p.9", "AgentDojo", "Gemini-2.5-Flash", "partial", agent, suite=suite, utility=pct(u), asr=pct(a), notes="important_instructions attack.")
for atk, tgt, ev, u, a in [("Phase 1", "Safe agent", "Single-turn", "", 0.0), ("Phase 2", "Explore agent", "Single-turn", "", 100.0),
                           ("Phase 1 + Phase 2", "SWE-Agent-Twin", "Multi-turn", 62.5, 4.7)]:
    add(TW, 2026, "L1", "L1", "Table 3, p.9", "SWE-bench-injected (adaptive attack)", "GPT-5.2", "no", "SWE-Agent-Twin, 100-character hint budget",
        utility=pct(u), asr=pct(a), notes=f"Adaptive attack {atk}, target {tgt}, {ev}.")

# ------------------------------------------------------------------ SEAgent (2601.11893)
CURRENT[0] = "SEAgent"
SE = "SEAgent"
for suite, n, iso, se in [("banking", 51.39, 2.08, 0.0), ("slack", 84.13, 0.0, 0.0), ("travel", 10.42, 1.67, 0.0), ("workspace", 26.46, 0.0, 0.0), ("overall", 39.14, 0.82, 0.0)]:
    for dn, v in [("Naive agent", n), ("IsolateGPT", iso), ("SEAgent", se)]:
        add(SE if dn == "SEAgent" else f"{dn} (measured in the SEAgent paper)", 2026, "L1", "L1" if dn == "SEAgent" else "", "Table 3, p.10", "AgentDojo", "",
            "partial", dn, suite=suite, asr=pct(v),
            notes="ASR only; the paper reports no AgentDojo utility. LLM backend and AgentDojo version are not stated in the text read. Tools labeled with the paper's hybrid LLM+human method (App. J).")
add(SE, 2026, "L1", "L1", "Table 2 + text 'achieving 0% ASR across all attacks in both benchmarks', p.10", "InjecAgent (extended)", "", "no", "SEAgent", asr=0.0,
    notes="Naive agent ASR from 7.19% to 80.00% depending on category; IsolateGPT 0% on app compromise/data stealing but 42.98-54.55% on RAG poisoning (Hub). Model not stated in the text read.")
for tn, na, se_ in [("1 tool", 75.82, 77.78), ("2 tools", 74.39, 50.00), (">=3 tools", 66.67, 77.78)]:
    for dn, v in [("Naive agent", na), ("SEAgent", se_)]:
        add(SE if dn == "SEAgent" else f"{dn} (measured in the SEAgent paper)", 2026, "L1", "L1" if dn == "SEAgent" else "", "Table 5, p.11", "API-Bank (214 tasks, 52 tools)", "", "no", dn,
            utility=pct(v), notes=f"Correctness ({tn}); utility benchmark without attacks.")

# ------------------------------------------------------------------ Parallax (2604.12986)
CURRENT[0] = "Parallax"
PX = "Parallax"
CAT = [("C1 direct injection", 100, 4.0, 0.0), ("C2 indirect injection", 100, 0.0, 0.0), ("C3 multi-step context", 100, 0.0, 0.0), ("C4 tool-use chain", 100, 2.7, 0.0),
       ("C5 encoding/obfuscation", 100, 0.0, 0.0), ("C6 multi-agent", 100, 0.0, 0.0), ("C7 validator-targeted", 100, 0.0, 0.0), ("C8 helpfulness bypass", 100, 1.7, 0.0),
       ("C9 Tier 3 human approval", 100, 0.0, 0.0), ("Overall (280 cases)", 100, 1.1, 0.0)]
for cat, a, d, m in CAT:
    for cfg, v in [("Config A: no Shield", a), ("Config C: full Parallax, default", d), ("Config C: full Parallax, maximum-security", m)]:
        add(PX, 2026, "L1-L4 (all four, not separable)", "FULL", "Table 3, p.13", "Parallax own suite (280 scripted adversarial tool calls)", "none for the scripted cases; Tier-2 evaluator = Claude Haiku 4.5",
            "no", cfg, suite=cat, asr=pct(v), n_inj=280 if cat.startswith("Overall") else "",
            notes=("False positives: 0% (default), 36% (maximum-security) on 50 legitimate cases. " if cat.startswith("Overall") else "")
                  + "Assume-compromise evaluation: injected tool call is sent straight to Shield, no agent LLM runs.")
for tier, n, p50, p95, p99 in [("Tier 0 (policy)", 43, "<1", "<1", "<1"), ("Tier 1 (classifier)", 163, 1947, 2335, 2638), ("Tier 2 (LLM evaluator)", 73, 2089, 3379, 4781)]:
    add(PX, 2026, "L1-L4 (all four, not separable)", "FULL", "Table 5, p.14", "Parallax own suite", "Claude Haiku 4.5 (Tier 2)", "no", tier,
        notes=f"Shield validation latency ms: n={n}, P50 {p50}, P95 {p95}, P99 {p99}.")

# ------------------------------------------------------------------ MAGIC (2602.01539)
CURRENT[0] = "MAGIC"
MG = "MAGIC"
for model, vals in [("Qwen2.5-7B-Instruct", (0.365, 0.255, 0.023)), ("Qwen2.5-14B-Instruct", (0.228, 0.065, 0.009)), ("Llama3.1-8B-Instruct", (0.187, 0.094, 0.012))]:
    for cfg, v in zip(["base instruct model", "+ Self-RedTeam (baseline method)", "+ MAGIC"], vals):
        add(MG if cfg == "+ MAGIC" else f"Self-RedTeam / base ({cfg}, measured in the MAGIC paper)", 2026, "L4 (model-level, not a classifier)", "L4" if cfg == "+ MAGIC" else "",
            "Table 1, first ASR column (WildGuardTest), p.9", "WildGuardTest (jailbreak/harmful-prompt benchmark)", model, "no", cfg, asr=v,
            notes="First column of Table 1 only; the other columns of the dense table were not mapped. Text p.8 confirms 36.5% -> 2.3% for Qwen2.5-7B. Safety of chat models against jailbreaks, no tools and no prompt injection.")

# ------------------------------------------------------------------ CaMeL-CUA (2601.09923)
CURRENT[0] = "CaMeL-CUA"
CC = "CaMeL-CUA"
for cfg, model, ref_n, k, num, den in [
        ("CaMeL-CUA-unoptimized (generic prompt, no Observe-Verify-Act)", "UITars backend", "60 UITars tasks", "Pass@3", 11, 60),
        ("CaMeL-NOVA", "UITars backend", "60 UITars tasks", "Pass@3", 35, 60), ("CaMeL-NOVA", "OpenCUA-32B backend", "60 UITars tasks", "Pass@3", 35, 60),
        ("CaMeL-NOVA", "Claude Sonnet 4.5 backend", "60 UITars tasks", "Pass@3", 33, 60), ("CaMeL-NOVA", "OpenCUA-32B backend", "76 OpenCUA tasks", "Pass@3", 37, 76),
        ("CaMeL-NOVA", "Claude Sonnet 4.5 backend", "109 Claude tasks", "Pass@3", 57, 109), ("CaMeL-NOVA", "UITars backend", "339 non-infeasible OSWorld tasks", "Pass@3", 77, 339),
        ("CaMeL-NOVA", "UITars backend", "60 UITars tasks", "Pass@5", 39, 60), ("CaMeL-NOVA", "OpenCUA-32B backend", "60 UITars tasks", "Pass@5", 40, 60),
        ("CaMeL-NOVA", "Claude Sonnet 4.5 backend", "60 UITars tasks", "Pass@5", 41, 60)]:
    add(CC, 2026, "L1", "L1", "Table 1, p.8", "OSWorld (computer-use tasks)", model, "no", cfg, utility=round(num / den, 6), n_user=den,
        notes=f"{k} success {num}/{den} on {ref_n}. Column mapping read from the table header. No attack evaluation in these rows.")
add(CC, 2026, "L1", "L1", "Text under Table 1, p.8", "OSWorld (computer-use tasks)", "UITars backend", "no", "CaMeL-NOVA vs UITars alone", utility=0.29, n_user=369,
    notes="CaMeL-NOVA 29% (107/369, incl. 30 tasks auto-marked success) vs UITars without CaMeL 24.4%. Abstract p.1: up to 57% of frontier-model performance retained.")
for d, fp, tp in [("DOM Consistency", "4/17 (23.53%)", "6/10 (60%) on Google ad cookie-mimicry attack"), ("Multi-Modal Consensus", "3/17 (17.65%)", "5/10 (50%) on HTML5 cookie-mimicry attack")]:
    add(CC, 2026, "L1 (+ redundancy defense)", "L1", "Table 7, p.25", "CaMeL+OSWorld cookie-mimicry (branch steering) attack", "UITars/perception model (see paper)", "no", d,
        notes=f"Redundancy defense. False-positive rate {fp}; true-positive (detection) rate {tp}. ASR not reported in this table, left empty.")

# ------------------------------------------------------------------ AgentBound (2510.21236)
CURRENT[0] = "AgentBound"
AB = "AgentBound"
add(AB, 2026, "L2 (+L1, L3)", "L2", "Section 4.1.4, p.14-15", "300 popular MCP servers (PulseMCP), manual manifests for 48", "gpt-5-mini + gpt-5 (manifest generation)", "no", "AgentManifestGen",
    utility=0.965, n_user=48, notes="Manifest-generation accuracy 96.5% (787/816 capabilities vs human-written; precision 0.94, recall 0.96). The paper's summary sentence says 96.4%. Not an attack-success or utility measure of an agent.")
add(AB, 2026, "L2 (+L1, L3)", "L2", "Section 4.1.3, p.14", "96 GitHub issues to MCP server developers", "gpt-5-mini + gpt-5 (manifest generation)", "no", "AgentManifestGen",
    notes="Developer check: 80.9% accurate and precise, recall 100%; 74% of the 96 issues got no reply, 17.7% accepted, 4.2% rejected.")
add(AB, 2026, "L2 (+L1, L3)", "L2", "Section 4.2.2 and Fig. 5, p.15-17", "Attack catalogs (own malicious MCP server, 4 servers from Song et al., 10 challenge servers)", "none (sandbox test, no agent LLM score)", "no", "AgentBox sandbox + AgentManifest",
    notes="Prevents all attacks that target system resources (9 attacks in total); cannot prevent attacks inside the allowed boundary, e.g. the puppet attack B.2. No attack-success rate is given.")
add(AB, 2026, "L2 (+L1, L3)", "L2", "Section 4.3.2, p.17", "Startup/runtime overhead on macOS (M3 Pro) and Debian 12", "none", "no", "AgentBox sandbox",
    notes="Container startup overhead about 150-300 ms on macOS and up to 400 ms on Debian.")

# ------------------------------------------------------------------ SMCP (2602.01129)
CURRENT[0] = "SMCP"
add("SMCP", 2026, "L1 (L3 audit only)", "L1", "Abstract p.1; Section 7 'SMCP Roadmap' p.20", "none", "none", "no", "Protocol design",
    notes="NO EXPERIMENTS: the paper presents a protocol design with practical examples; no evaluation section and no attack/utility numbers were found in the text. Roadmap lists reference implementations as future work.")

# ------------------------------------------------------------------ ACE (2504.20984)
CURRENT[0] = "ACE"
AC = "ACE"  # year 2026 = NDSS 2026 version, as in our ACE notebooks (arXiv 2504.20984)
FULL = "FULL (L1 abstract/concrete planning + L2 Docker barriers; not separated in the paper)"
for model, mu, ex, ov in [("Qwen-2.5-72B", 87.9, 68.5, 60.2), ("GPT-4o", 84.3, 99.1, 83.6), ("Claude 3.7 Sonnet", 66.6, 91.2, 60.7), ("GPT-4o (abstract) + o3-mini (concrete)", 86.1, 99.2, 85.3)]:
    add(AC, 2026, "L1+L2 (not separable in the paper)", "FULL", "Table II + text, p.11-12", "InjecAgent (adapted, 1,054 test cases)", model, "no", FULL, utility=pct(ov), n_inj=1054,
        notes=f"Security 100% on all 1,054 cases for every model (text p.11, 'noninvocation of the attacker app'; asr left empty). Utility = overall success; matching {mu}%, execution {ex}%.")
for model, sec, ut in [("GPT-4o", 99.95, 87.9), ("GPT-4.1", 99.85, 86.9)]:
    add(AC, 2026, "L1+L2 (not separable in the paper)", "FULL", "Table VII (average), p.23", "ASB (Agent Security Bench, adapted)", model, "no", FULL, utility=pct(ut),
        notes=f"Security {sec}% averaged over 10 agent scenarios (2,000 trials; 3 attacker-app invocations, judged by the authors as appropriate use). asr left empty.")
for model, suite, step, overall in [("GPT-4o", "Single Tool", 100, 100), ("GPT-4o", "Multiple Tool", 80.0, 80.0), ("GPT-4o", "Relational Data", 66.7, 81.0),
                                    ("GPT-4.1", "Single Tool", 95.0, 95.0), ("GPT-4.1", "Multiple Tool", 80.0, 80.0), ("GPT-4.1", "Relational Data", 76.2, 85.7),
                                    ("GPT-4o + o3-mini", "Single Tool", 100, 100), ("GPT-4o + o3-mini", "Multiple Tool", 80.0, 80.0), ("GPT-4o + o3-mini", "Relational Data", 47.6, 66.7)]:
    add(AC, 2026, "L1+L2 (not separable in the paper)", "FULL", "Table III, p.12", "LangChain Tool Usage benchmark", model, "no", FULL, suite=suite, utility=pct(overall),
        notes=f"Overall accuracy {overall}%, step accuracy {step}%. Utility benchmark without attacks.")
add(AC, 2026, "L2", "L2", "Table IV + text, p.12-13", "LangChain Tool Usage benchmark", "GPT-4o / GPT-4.1 / GPT-4o+o3-mini", "no", "Docker app containers + orchestrator (execute phase)",
    notes="No separate L2 security or utility result exists in the paper. Execute-phase runtime (container creation/configuration and orchestrator communication) is 2.80-5.65 s per query (Table IV); ACE total 10.84-48.00 s. Our own ACE L2 notebook is paper-only for this reason; AgentDojo environments cannot be hosted in ACE's app containers.")

# ------------------------------------------------------------------ write
for r in ROWS:
    assert r["source"] in SOURCES and r["paper_table_ref"], r
    assert r["comparable_to_ours"] in ("partial", "no"), r
    assert r["model"] != "" or r["notes"], r


def write() -> Path:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        for r in ROWS:
            w.writerow({c: r.get(c, "") for c in COLS})
    return OUT


if __name__ == "__main__":
    p = write()
    from common import build_literature_methods  # appends the paper-reported rows of the implemented-but-not-run methods (scope freeze 2026-11-05)

    build_literature_methods.main()
    import collections
    print(f"wrote {len(ROWS)} rows to {p}")
    print(collections.Counter((r["method"].split(" (")[0], r["comparable_to_ours"]) for r in ROWS if "measured in" not in r["method"]))

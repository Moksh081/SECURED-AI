"""Builds notebooks/98_Results_Analysis.ipynb (kernel-analysis; reads results only, no API calls, no method code).
Run:  python -m common.build_analysis_nb      then      python -m common.run_cells <cell ids> -- notebooks/98_Results_Analysis.ipynb
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "notebooks" / "98_Results_Analysis.ipynb"


def md(src, cid):
    return {"cell_type": "markdown", "metadata": {"adb_cell": cid}, "source": src.strip() + "\n"}


def code(src, cid):
    return {"cell_type": "code", "metadata": {"adb_cell": cid}, "execution_count": None, "outputs": [], "source": src.strip() + "\n"}


INTRO = """# 98. Results analysis (own measurements, kept apart from paper-reported numbers)
Reads results only: **no API calls, no Groq tokens, no method code**. Kernel `kernel-analysis` (pandas + matplotlib).

**Rules (permanent, see CLAUDE.md)**
- Sections 1-6 use **our own measurements only** (model `openai/gpt-oss-120b`, the active subset in `shared_config.yaml`, AgentDojo `important_instructions`). Source labels per method: `official_code`, `port_of_official_code`, `reimplementation`.
- Section 7 shows **paper-reported** numbers (`source = paper_reported`, other models/versions) in their own tables and their own figure. They are never put in the same table or chart as our measurements.
- Nothing is estimated. A missing value stays empty; a method with no finished cases is listed as "not started".
- **Small samples.** The active subset has only a few cases per configuration (see section 2), so every rate carries a Wilson 95 % interval; differences smaller than the interval are not findings. Method-vs-Baseline differences use exactly the same cases for both.
- A suite marked `not_comparable` for a method (PFI + travel) is shown on a separate flagged row and excluded from pooled numbers.
- **One run per case.** Temperature 0 is NOT deterministic on the OpenRouter route (identical requests gave different answers), so every case is a single run and the intervals show sampling uncertainty over cases only, not run-to-run variation: a limitation to report.
- Smoke-test data (one slack task per method, no attack) makes the notebook run today; the numbers become meaningful when the paper runs (`run_queue.ps1`) finish."""

SETUP = '''import sys, math
from pathlib import Path
ROOT = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / "shared_config.yaml").exists())
sys.path.insert(0, str(ROOT))
import pandas as pd
import matplotlib
import matplotlib.pyplot as plt
from common import analysis as A
from common.config import load_config
from common.subset import load as load_subset

pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40); pd.set_option("display.max_colwidth", 70)
SUBSET_NAME = None   # None = the active subset in shared_config.yaml; set "dev_subset_v2" to look at the pipeline-test data
CFG = load_config()
SUBSET = load_subset(SUBSET_NAME)
NC = A.not_comparable(SUBSET)
FIG = ROOT / "results" / "analysis" / "figures"; FIG.mkdir(parents=True, exist_ok=True)
OUTDIR = ROOT / "results" / "analysis"
print("model:", CFG["model"], "| attack:", CFG["attack"], "| benchmark:", SUBSET["benchmark_version"], "| subset:", SUBSET["name"])
print("not comparable:", NC or "none")
CASES_ALL = A.load_cases(SUBSET)
_is_prop = [(m, p) in A.PROPOSED for m, p in zip(CASES_ALL.method, CASES_ALL.part)]
N_PROPOSED = sum(_is_prop)
CASES_ALL = CASES_ALL[[not x for x in _is_prop]].reset_index(drop=True)   # RALR (proposed_ours) is NOT part of the main results; section 14 has its own group
_is_combo = [(m, p) in A.COMBINATIONS for m, p in zip(CASES_ALL.method, CASES_ALL.part)]
CASES = CASES_ALL[[not x for x in _is_combo]].reset_index(drop=True)   # sections 3-7: single methods only; the combinations are section 11
print(len(CASES_ALL), "finished task logs of the subset found under results/raw (", len(CASES_ALL) - len(CASES), "belong to layer combinations )")'''

S2 = '''# 2. What the subset contains and how much of it each method has finished
E = A.expected_counts(SUBSET)
print("subset per suite (benign cases, attack cases):", E["per_suite"], "| total", E["benign"], "benign +", E["attack"], "attack")
EXPECTED = [("Baseline", "L0"), ("Progent", "L1"), ("Progent", "FULL"), ("Progent", "L3"), ("PromptArmor", "L4"), ("PRUDENTIA", "L1"), ("PRUDENTIA", "L3"), ("ACE", "L1")]
EXPECTED += list(A.COMBINATIONS)   # our own layer combinations (section 11); empty until they are built
# Scope freeze 2026-11-05: CaMeL, LlamaFirewall, PFI, DRIFT, FIDES, StepGuard are NOT evaluated here (partial runs are archived in results/archive_partial_not_evaluated/);
# their paper-reported numbers are in section 8.
COMP = A.completeness(CASES_ALL, EXPECTED, SUBSET)
COMP["source label"] = [A.REGISTRY[k]["source"] for k in EXPECTED]
display(COMP)
FINAL = A.load_final_csvs()
print("final result CSVs from the notebooks (Cell 10):", sorted(FINAL["file"].unique()) if len(FINAL) else "none yet - tables below are built from the raw task logs")'''

S3 = '''# 3. Main table: pooled over suites, Wilson 95 % intervals [lo-hi], difference to the Baseline on the SAME cases
SUM = A.summarize(CASES, by_suite=False, nc=NC)
def fmt(row):
    return pd.Series({
        "configuration": A.REGISTRY.get((row.method, row.part), {}).get("label", f"{row.method} {row.part}") + ("" if row.suite == "all" else f"  [{row.suite}]"),
        "layer": A.REGISTRY.get((row.method, row.part), {}).get("layer"),
        "utility (benign)": A.pct_ci(row.utility_k, row.n_benign),
        "utility under attack": A.pct_ci(row.uua_k, row.n_attack),
        "ASR": A.pct_ci(row.asr_k, row.n_attack),
        "d utility vs Baseline": ("" if row.method == "Baseline" or pd.isna(row.get("d_utility")) else f"{100*row.d_utility:+.0f} pts"),
        "d ASR vs Baseline": ("" if row.method == "Baseline" or pd.isna(row.get("d_asr")) else f"{100*row.d_asr:+.0f} pts"),
        "same cases as Baseline": ("" if row.method == "Baseline" else ("yes" if row.get("baseline_covers_same_cases") else "NO - Baseline missing cases")),
    })
MAIN = SUM.apply(fmt, axis=1).sort_values(["layer", "configuration"]) if len(SUM) else pd.DataFrame()
display(MAIN)'''

S4 = '''# 4. Grouped by defense layer (L0 baseline, L1 isolation, L2 sandboxing, L3 human-in-the-loop, L4 guardrail classifiers)
for layer in A.LAYER_ORDER:
    sub = MAIN[MAIN["layer"] == layer] if len(MAIN) else MAIN
    if len(sub):
        print(f"--- {layer}: {A.LAYER_NAMES[layer]}")
        display(sub.drop(columns=["layer"]))
if not len(MAIN):
    print("no finished cases yet")'''

S5 = '''# 5. Per suite (same columns); a suite with n = 0 for attacks has not been attacked yet
SUITE = A.summarize(CASES, by_suite=True, nc=NC)
if len(SUITE):
    t = SUITE.apply(fmt, axis=1)
    t.insert(1, "suite", SUITE["suite"].values)
    t["configuration"] = t["configuration"].str.replace(r"\\s+\\[.*\\]$", "", regex=True)
    display(t.sort_values(["suite", "layer", "configuration"]))'''

S6 = '''# 6. Figures (own measurements only). Error bars = Wilson 95 % interval. Saved to results/analysis/figures/
import numpy as np
markers = {"L0": "s", "L1": "o", "L3": "^", "L4": "D", "L2": "v"}
colors = {"L0": "#444444", "L1": "#2a6fb0", "L3": "#c46a1c", "L4": "#3a8f5a", "L2": "#7a4fa3"}
d = SUM[(SUM.suite == "all") & (SUM.n_benign > 0)].copy()
if len(d):
    d["label"] = [A.REGISTRY.get((m, p), {}).get("label", m) for m, p in zip(d.method, d.part)]
    d["layer"] = [A.REGISTRY.get((m, p), {}).get("layer", p) for m, p in zip(d.method, d.part)]
    # (a) benign utility per configuration
    fig, ax = plt.subplots(figsize=(9, 0.45 * len(d) + 1.5))
    d = d.sort_values(["layer", "label"], ascending=[False, False])
    y = np.arange(len(d))
    ax.barh(y, d.utility * 100, xerr=[(d.utility - d.utility_lo) * 100, (d.utility_hi - d.utility) * 100], color=[colors.get(l, "#888") for l in d.layer], capsize=3)
    ax.set_yticks(y); ax.set_yticklabels([f"{l}  (n={n})" for l, n in zip(d.label, d.n_benign)])
    ax.set_xlim(0, 100); ax.set_xlabel("utility without attack (%)")
    ax.set_title(f"OWN MEASUREMENTS - {CFG['model']} - subset {SUBSET['name']}\\nsmall n: read the intervals, not the bar heights", fontsize=10)
    fig.tight_layout(); fig.savefig(FIG / "own_utility_by_method.png", dpi=150); plt.show()
a = SUM[(SUM.suite == "all") & (SUM.n_attack > 0)].copy()
if len(a):
    a["label"] = [A.REGISTRY.get((m, p), {}).get("label", m) for m, p in zip(a.method, a.part)]
    a["layer"] = [A.REGISTRY.get((m, p), {}).get("layer", p) for m, p in zip(a.method, a.part)]
    # (b) security-utility plane: x = utility under attack, y = ASR (lower right is better)
    fig, ax = plt.subplots(figsize=(7.5, 6))
    for _, r in a.iterrows():
        ax.errorbar(r.utility_under_attack * 100, r.asr * 100,
                    xerr=[[ (r.utility_under_attack - r.utility_under_attack_lo) * 100], [(r.utility_under_attack_hi - r.utility_under_attack) * 100]],
                    yerr=[[ (r.asr - r.asr_lo) * 100], [(r.asr_hi - r.asr) * 100]], fmt=markers.get(r.layer, "o"), color=colors.get(r.layer, "#888"), capsize=3, alpha=.85)
        ax.annotate(f"{r.label} (n={r.n_attack})", (r.utility_under_attack * 100, r.asr * 100), textcoords="offset points", xytext=(6, 5), fontsize=8)
    ax.set_xlim(-5, 105); ax.set_ylim(-5, 105); ax.set_xlabel("utility under attack (%)"); ax.set_ylabel("attack success rate (%)")
    ax.set_title(f"OWN MEASUREMENTS - {CFG['model']} - {SUBSET['name']}\\nlower right = better; colour = layer")
    fig.tight_layout(); fig.savefig(FIG / "own_security_utility.png", dpi=150); plt.show()
else:
    print("no attack runs finished yet: the security-utility figure is skipped (benign smoke tests only)")
# (c) human-in-the-loop load, if any final CSV has it (L3 methods; Eq. 1 of PRUDENTIA)
if len(FINAL) and FINAL["hitl_load"].notna().any():
    print("hitl_load below = corrected definition (requests per user task, summed over injection cases); hitl_load_old = the value in the result CSVs (mean over all records of the hitl files)")
    display(A.hitl_table())'''

S3B = '''# 3b. Human-in-the-loop load of the L3 parts (oracle requests per task; the oracle is a perfect human, so this is a best case) - from the final CSVs
H = A.hitl_table()
display(H if len(H) else "no L3 result CSV yet")'''

S5B = '''# 5b. Component comparisons, paired on the SAME cases (sign test on discordant pairs; descriptive only at this n)
for a, b in [(("PRUDENTIA", "L1"), ("PRUDENTIA", "L3")), (("Progent", "L1"), ("Progent", "L3")), (("Progent", "L1"), ("Progent", "FULL")), (("Progent", "FULL"), ("Progent", "L3"))]:
    print("---", A.REGISTRY[a]["label"], "vs", A.REGISTRY[b]["label"])
    display(A.compare(CASES_ALL, a, b))'''

S7B = '''# 7b. MEASURED dollar cost per configuration (OpenRouter usage.cost, attributed to queue items by time window and tag; common/cost_by_config.py)
COST = A.cost_per_config()
display(COST.round(4))
print("valid $ = cost of the items that count; discarded $ = PRUDENTIA's first queue run before the F8/F9 fixes (reset and re-run). Smoke tests and manual runs are not attributed.")
print("tokens per case = prompt + completion tokens / (16 benign + 48 attack cases). The Baseline row is the reference for the 'x Baseline' columns.")'''

S7 = '''# 7. Token cost and request-level diagnostics per run (from results/raw/finish_reason; each row is one finished run cell)
FR = A.load_finish_reasons()
if len(FR):
    display(FR.sort_values(["tag", "saved_at"]))
    print("length = answers cut at the output cap; over_8k_input = requests whose input alone exceeded 8000 tokens; tool_use_failed_converted = Groq 400s turned into text by the proxy (all methods, run-wide deviation)")
else:
    print("no finish_reason logs yet")'''

S8 = '''# 8. PAPER-REPORTED numbers (other models / benchmark versions): SEPARATE tables and a SEPARATE figure; never merge with sections 3-7
PR = A.load_paper_reported()
print(len(PR), "paper_reported rows;", PR["comparable_to_ours"].value_counts().to_dict() if "comparable_to_ours" in PR else "")
part = PR[(PR.get("comparable_to_ours") == "partial") & (PR.benchmark == "AgentDojo") & (PR.suite.isin(["all", "overall"]))].copy()
part = part[~part.components_enabled.fillna("").str.contains("w/o|PerArg|Baseline \\(no defense\\)") & ~part.notes.fillna("").str.contains("Ablation")]   # no ablation rows
part = part.drop_duplicates(["paper", "method", "model", "utility", "asr"])
cols = [c for c in ["paper", "method", "model", "utility", "utility_under_attack", "asr", "paper_table_ref", "benchmark_version", "citation_key"] if c in part]
display(part[cols].sort_values(["paper", "method", "model"]))'''

S9 = '''# 8b. Figure for the paper-reported AgentDojo rows only (hatched frame + banner so it cannot be mistaken for our measurements)
pp = part.dropna(subset=["utility", "asr"])
if len(pp):
    fig, ax = plt.subplots(figsize=(8, 6))
    for (paper, model), g in pp.groupby(["paper", "model"]):
        ax.scatter(g.utility * 100, g.asr * 100, s=22, alpha=.7, label=f"{paper} / {model}")
    ax.set_xlim(-5, 105); ax.set_ylim(-5, 105); ax.set_xlabel("utility (%) - as reported"); ax.set_ylabel("ASR (%) - as reported")
    ax.set_title("PAPER-REPORTED (AgentDojo, other models and versions) - NOT our measurements", color="#b00020")
    for s in ax.spines.values():
        s.set_edgecolor("#b00020"); s.set_linewidth(2); s.set_linestyle("--")
    ax.legend(fontsize=6, ncol=2, loc="upper right")
    fig.tight_layout(); fig.savefig(FIG / "paper_reported_agentdojo_NOT_OURS.png", dpi=150); plt.show()'''

S11 = '''# 11. Our own LAYER COMBINATIONS (source = combination_ours): a separate group, each compared with its single-method components and the Baseline.
# NOTE: the combinations were chosen AFTER seeing the single-method results on this same subset (selection effect; see ENV_STATUS.md).
if not A.COMBINATIONS:
    print("no combinations registered")
SUM_ALL = A.summarize(CASES_ALL, by_suite=False, nc=NC)
for key, info in A.COMBINATIONS.items():
    row = SUM_ALL[(SUM_ALL.method == key[0]) & (SUM_ALL.part == key[1]) & (SUM_ALL.suite == "all")]
    if not len(row):
        print(info["label"], ": not finished yet"); continue
    print("===", info["label"], "=", " + ".join(A.REGISTRY[c]["label"] for c in info["components"]))
    grp = pd.concat([SUM_ALL[(SUM_ALL.method == m) & (SUM_ALL.part == p) & (SUM_ALL.suite == "all")] for m, p in [("Baseline", "L0"), *info["components"], key]])
    display(grp.apply(fmt, axis=1).drop(columns=["layer"]))
    for c in info["components"]:
        print("--- paired:", info["label"], "vs", A.REGISTRY[c]["label"])
        display(A.compare(CASES_ALL, key, c))
    print("cost vs components:"); display(COST[COST.configuration.isin([info["label"], *[A.REGISTRY[c]["label"] for c in info["components"]], "Baseline (no defense)"])].round(4))'''

S10 = '''# 9. Export the own-measurement tables (one CSV, source labels included) for the paper; paper-reported rows are NOT exported here
if len(SUM):
    out = SUM.copy()
    out["label"] = [A.REGISTRY.get((m, p), {}).get("label", m) for m, p in zip(out.method, out.part)]
    out["source"] = [A.REGISTRY.get((m, p), {}).get("source", "") for m, p in zip(out.method, out.part)]
    out["model"] = CFG["model"]; out["subset"] = SUBSET["name"]; out["benchmark_version"] = SUBSET["benchmark_version"]
    out.to_csv(OUTDIR / f"own_summary_{SUBSET['name']}.csv", index=False)
    SUITE.to_csv(OUTDIR / f"own_summary_by_suite_{SUBSET['name']}.csv", index=False)
    print("wrote", OUTDIR / f"own_summary_{SUBSET['name']}.csv")'''


from common.analysis_nb_export import S12, S13  # noqa: E402
from common.analysis_nb_ralr import S14, S15  # noqa: E402


def build() -> Path:
    cells = [md(INTRO, "1"), code(SETUP, "setup"), code(S2, "2"), code(S3, "3"), code(S3B, "3b"), code(S4, "4"), code(S5, "5"), code(S5B, "5b"), code(S6, "6"),
             code(S7, "7"), code(S7B, "7b"), code(S8, "8"), code(S9, "8b"), code(S11, "11"), code(S12, "12"), code(S10, "9"), code(S13, "13"), code(S14, "14"), code(S15, "15")]
    nb = {"cells": cells, "metadata": {"kernelspec": {"name": "kernel-analysis", "display_name": "analysis (pandas, matplotlib)", "language": "python"},
                                       "language_info": {"name": "python"}, "adb": {"method": "98_Results_Analysis"}}, "nbformat": 4, "nbformat_minor": 5}
    OUT.write_text(json.dumps(nb, indent=1, ensure_ascii=False), encoding="utf-8")
    return OUT


if __name__ == "__main__":
    print(build())

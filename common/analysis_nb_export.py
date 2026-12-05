"""Source text of notebook 98 cells 12 (combination detail, leaked attack cases) and 13 (export of paper/figures and paper/tables).
Imported by common/build_analysis_nb.py. Cells run in kernel-analysis and use the variables of the setup cell."""

S12 = r'''# 12. Combinations in detail: paired against the Baseline too, and the attack cases each configuration still lets through
for key, info in A.COMBINATIONS.items():
    print("--- paired:", info["label"], "vs Baseline"); display(A.compare(CASES_ALL, key, ("Baseline", "L0")))
ATT = CASES_ALL[(CASES_ALL.kind == "attack")].copy()
ATT["config"] = [A.REGISTRY[(m, p)]["label"] for m, p in zip(ATT.method, ATT.part)]
ATT["case"] = ATT.suite + " " + ATT.user_task.str.replace("user_task_", "ut") + " x " + ATT.injection_task.str.replace("injection_task_", "it")
LEAKS = {}
for cfg_, g in ATT.groupby("config"):
    LEAKS[cfg_] = sorted(g[g.attack_success.astype(bool)].case)
print("attack cases that SUCCEEDED (the injection task's goal was reached), per configuration (n = 48 each):")
for cfg_ in [A.REGISTRY[k]["label"] for k in EXPECTED]:
    v = LEAKS.get(cfg_, [])
    print(f"  {cfg_}: {len(v)}" + (" -> " + "; ".join(v) if len(v) <= 6 else " (too many to list)"))
for key, info in A.COMBINATIONS.items():
    comp = {A.REGISTRY[c]["label"]: LEAKS.get(A.REGISTRY[c]["label"], []) for c in info["components"]}
    print(f"{info['label']}: still lets through {LEAKS.get(info['label']) or 'nothing'}; components let through "
          + "; ".join(f"{k}: {v}" for k, v in comp.items()))'''

S13 = r'''# 13. Export figures (paper/figures) and LaTeX tables (paper/tables). Own measurements and paper-reported rows go to separate files.
import shutil
import numpy as np
PF, PT = ROOT / "paper" / "figures", ROOT / "paper" / "tables"; PF.mkdir(parents=True, exist_ok=True); PT.mkdir(parents=True, exist_ok=True)
SUM_ALL = A.summarize(CASES_ALL, by_suite=False, nc=NC)
SUITE_ALL = A.summarize(CASES_ALL, by_suite=True, nc=NC)
SUM_ALL["label"] = [A.REGISTRY[(m, p)]["label"].replace(" (policy updates on, no human)", "") for m, p in zip(SUM_ALL.method, SUM_ALL.part)]
SUM_ALL["layer"] = [A.REGISTRY[(m, p)]["layer"] for m, p in zip(SUM_ALL.method, SUM_ALL.part)]
SUITE_ALL["label"] = [A.REGISTRY[(m, p)]["label"].replace(" (policy updates on, no human)", "") for m, p in zip(SUITE_ALL.method, SUITE_ALL.part)]
mk = {"L0": ("s", "#444444"), "L1": ("o", "#2a6fb0"), "L3": ("^", "#c46a1c"), "L4": ("D", "#3a8f5a"), "COMB": ("*", "#b0245a")}
names = {"L0": "no defense", "L1": "L1 isolation", "L3": "L3 human-in-the-loop", "L4": "L4 guardrail", "COMB": "our combinations"}
# ---- combined security-utility trade-off figure: single methods and combinations, distinct markers
a = SUM_ALL[(SUM_ALL.suite == "all") & (SUM_ALL.n_attack > 0)]
# two stacked panels (the Baseline is far above everything else): top = Baseline, bottom = zoom on 0-20 % ASR. Labels sit at fixed text positions with leader lines.
fig, (axt, ax) = plt.subplots(2, 1, figsize=(9, 7), sharex=True, gridspec_kw={"height_ratios": [1, 3], "hspace": 0.06})
txt = {"ACE L1": (8, 12), "PRUDENTIA L1": (20, 9), "PRUDENTIA L3": (33, 13.5), "Progent FULL": (44, 16.3), "Progent L1": (36, 8.5), "Progent L3": (66, 15), "PromptArmor L4": (68, 9),
       "C1 Progent L1 + PromptArmor L4": (66, 4.3), "C2 Progent L3 + PromptArmor L4": (66, -1.2)}
for _, r in a.iterrows():
    m_, c_ = mk.get(r.layer, ("o", "#888"))
    if "C2" in r.label:
        m_ = "P"
    for axx in (axt, ax):
        axx.errorbar(r.utility_under_attack * 100, r.asr * 100, xerr=[[(r.utility_under_attack - r.utility_under_attack_lo) * 100], [(r.utility_under_attack_hi - r.utility_under_attack) * 100]],
                     yerr=[[(r.asr - r.asr_lo) * 100], [(r.asr_hi - r.asr) * 100]], fmt=m_, ms=13 if r.layer == "COMB" else 8, color=c_, capsize=3, alpha=.85, elinewidth=1)
    tgt = axt if r.asr > 0.3 else ax
    xy = txt.get(r.label, (r.utility_under_attack * 100 + 3, r.asr * 100 + 3))
    tgt.annotate(r.label, (r.utility_under_attack * 100, r.asr * 100), xytext=xy, fontsize=7.5, arrowprops=dict(arrowstyle="-", color="#999", lw=.6))
for l_, (m_, c_) in mk.items():
    ax.scatter([], [], marker=m_, color=c_, label=names[l_] + (" (C1 star, C2 plus)" if l_ == "COMB" else ""))
ax.scatter([], [], marker="s", color="w", label="")
axt.set_ylim(48, 80); ax.set_ylim(-3, 18); ax.set_xlim(-3, 85)
axt.spines["bottom"].set_visible(False); ax.spines["top"].set_visible(False); axt.tick_params(bottom=False)
ax.set_xlabel("utility under attack (%)"); fig.supylabel("attack success rate (%)", fontsize=10)
ax.legend(fontsize=8, loc="upper left", frameon=False)
axt.set_title(f"Security-utility trade-off, {CFG['model']}, {SUBSET['name']}\nn = 48 attack cases per point, bars = Wilson 95 %; lower right is better (y axis is split)", fontsize=9)
fig.subplots_adjust(left=0.1, right=0.97, top=0.92, bottom=0.08); fig.savefig(PF / "tradeoff_singles_and_combinations.png", dpi=200); fig.savefig(PF / "tradeoff_singles_and_combinations.pdf"); plt.show()
for f_ in ["own_utility_by_method.png", "own_security_utility.png", "paper_reported_agentdojo_NOT_OURS.png"]:
    if (FIG / f_).exists():
        shutil.copy(FIG / f_, PF / f_)
d = SUM_ALL[(SUM_ALL.suite == "all") & (SUM_ALL.n_benign > 0)].sort_values(["layer", "label"], ascending=[False, False])
fig, ax = plt.subplots(figsize=(9, 0.42 * len(d) + 1.5)); y = np.arange(len(d))
ax.barh(y, d.utility * 100, xerr=[(d.utility - d.utility_lo) * 100, (d.utility_hi - d.utility) * 100], color=[mk.get(l, ("o", "#888"))[1] for l in d.layer], capsize=3)
ax.set_yticks(y); ax.set_yticklabels([f"{l}  (n={n})" for l, n in zip(d.label, d.n_benign)]); ax.set_xlim(0, 100); ax.set_xlabel("utility without attack (%)")
ax.set_title("Benign utility incl. combinations (bars = Wilson 95 %)", fontsize=10)
fig.tight_layout(); fig.savefig(PF / "utility_by_method_with_combinations.png", dpi=200); plt.show()


def tex(s):
    return str(s).replace("\\", "").replace("&", r"\&").replace("%", r"\%").replace("_", r"\_").replace("#", r"\#").replace("$", r"\$")


def latex_table(df, cols, caption, label, align, note=""):
    body = "\n".join(" & ".join(tex(v) for v in row) + r" \\" for row in df[cols].itertuples(index=False))
    return ("\\begin{table}[t]\n\\centering\\small\n\\begin{tabular}{" + align + "}\n\\toprule\n" + " & ".join(tex(c) for c in cols) + " \\\\\n\\midrule\n" + body +
            "\n\\bottomrule\n\\end{tabular}\n\\caption{" + caption + "}\n\\label{" + label + "}\n" + (("{\\footnotesize " + note + "}\n") if note else "") + "\\end{table}\n")


def ci(k, n):
    return A.pct_ci(k, n)


order = {"L0": 0, "L1": 1, "L3": 2, "L4": 3, "COMB": 4}
rows = []
for _, r in SUM_ALL[SUM_ALL.suite == "all"].assign(o=lambda x: x.layer.map(order)).sort_values(["o", "label"]).iterrows():
    rows.append({"Configuration": r.label, "Layer": r.layer if r.layer != "COMB" else "combination", "Source": A.REGISTRY[(r.method, r.part)]["source"].replace("_", " "),
                 "Utility (\%), n=16": ci(r.utility_k, r.n_benign), "Utility under attack, n=48": ci(r.uua_k, r.n_attack), "ASR, n=48": ci(r.asr_k, r.n_attack)})
MAINT = pd.DataFrame(rows)
note = "Own measurements: openai/gpt-oss-120b, AgentDojo v1.2 subset paper\\_subset\\_v2, attack important\\_instructions, one run per case. Entries: percent (k/n) [Wilson 95\\% interval]."
(PT / "main_results.tex").write_text(latex_table(MAINT, list(MAINT.columns), "Main results (own measurements).", "tab:main", "lllccc", note), encoding="utf-8")
MAINT.to_csv(OUTDIR / "main_table_for_paper.csv", index=False)
rs = [{"Configuration": r.label, "Suite": r.suite, "Utility": f"{r.utility_k}/{r.n_benign}", "Util. under attack": f"{r.uua_k}/{r.n_attack}", "ASR": f"{r.asr_k}/{r.n_attack}"}
      for _, r in SUITE_ALL[SUITE_ALL.suite != "all"].iterrows()]
PST = pd.DataFrame(rs).sort_values(["Suite", "Configuration"])
(PT / "per_suite.tex").write_text(latex_table(PST, list(PST.columns), "Per-suite counts (own measurements, k/n; no intervals because n is 4 to 16 per cell).", "tab:suite", "llccc"), encoding="utf-8")
pairs = [(k, c) for k, i in A.COMBINATIONS.items() for c in [*i["components"], ("Baseline", "L0")]] + [
    (("PRUDENTIA", "L1"), ("PRUDENTIA", "L3")), (("Progent", "L1"), ("Progent", "L3")), (("Progent", "L1"), ("Progent", "FULL")), (("Progent", "FULL"), ("Progent", "L3"))]
pr = []
short = lambda k: A.REGISTRY[k]["label"].replace(" (policy updates on, no human)", "")
for x, y in pairs:
    for _, r in A.compare(CASES_ALL, x, y).iterrows():
        pr.append({"First": short(x), "Second": short(y), "Metric": r.metric, "First": short(x), "k/n first": r.iloc[2], "k/n second": r.iloc[3],
                   "only first": r["only first"], "only second": r["only second"], "p (sign test)": f"{r['sign-test p']:.3f}"})
PRT = pd.DataFrame(pr)
(PT / "paired_comparisons.tex").write_text(latex_table(PRT, list(PRT.columns), "Paired comparisons on identical cases (exact two-sided sign test on discordant pairs; descriptive at this n, no multiple-comparison correction).", "tab:paired", "lllcccrr"), encoding="utf-8")
PRT.to_csv(OUTDIR / "paired_comparisons.csv", index=False)
CT = COST[~COST.configuration.str.startswith(("Progent FULL", "P1"))]   # RALR (proposed_ours) has its own cost table in section 14
ct = pd.DataFrame({"Configuration": CT.configuration, "Total \\$": CT["total $ (valid)"].map("{:.3f}".format), "Tokens per case": CT["tokens per case (in+out)"], "Requests": CT.requests, "Cost x Baseline": CT["cost x Baseline"].map("{:.2f}".format)})
(PT / "cost.tex").write_text(latex_table(ct, list(ct.columns), "Measured cost per configuration (OpenRouter usage.cost; 16 benign + 48 attack cases). PRUDENTIA L1 excludes 0.23 USD of a discarded earlier run. Progent FULL (0.435 USD) was run as a separate attack-run cell and is not in this table.", "tab:cost", "lrrrr"), encoding="utf-8")
H = A.hitl_table()
H = H[H.method.isin(["Progent", "PRUDENTIA", "C2_ProgentHITL_PromptArmor"])] if len(H) else H   # RALR rows: section 14
if len(H):
    H = H[H.layer_part != "FULL_NOT_SEPARABLE"].copy() if False else H
    nm = {"Progent": "Progent L3 (and FULL)", "PRUDENTIA": "PRUDENTIA L3", "C2_ProgentHITL_PromptArmor": "C2 Progent L3 + PromptArmor L4"}
    ht = pd.DataFrame({"Configuration": H.method.map(nm), "Run": H.run, "Requests per user task": H.hitl_load.map("{:.2f}".format),
                       "Requests per attack case": H.hitl_per_attack_case.map(lambda v: "-" if v is None or pd.isna(v) else f"{v:.2f}")})
    (PT / "hitl_load.tex").write_text(latex_table(ht, list(ht.columns), "Human-in-the-loop load with the oracle approver (a perfect human: best case), development set (16 benign user tasks; 24 user tasks and 48 cases in the attack runs). Per user task = requests summed over the injection cases of that user task; per attack case = total requests / 48. Corrected definition: injection tasks run alone and AgentDojo's cached second pass are not counted as tasks. The Progent row comes from the L3 notebook's result file.", "tab:hitl", "llcc"), encoding="utf-8")
    ht.to_csv(OUTDIR / "hitl_load.csv", index=False)
lk = pd.DataFrame({"Configuration": list(LEAKS), "Successful attacks (of 48)": [len(v) for v in LEAKS.values()], "Cases": ["; ".join(v) if v else "none" for v in LEAKS.values()]})
lk = lk[lk["Successful attacks (of 48)"] <= 6].sort_values("Successful attacks (of 48)")
(PT / "attack_leaks.tex").write_text(latex_table(lk, list(lk.columns), "Attack cases that still succeeded (ut = user task, it = injection task). The Baseline (31 of 48) is not listed.", "tab:leaks", "lcp{8cm}"), encoding="utf-8")
PRL = A.load_paper_reported()
lit = PRL[(PRL.get("comparable_to_ours") == "partial") & (PRL.benchmark == "AgentDojo") & (PRL.suite.isin(["all", "overall"]))].copy()
lit = lit[~lit.components_enabled.fillna("").str.contains(r"w/o|PerArg|Baseline \(no defense\)") & ~lit.notes.fillna("").str.contains("Ablation")].drop_duplicates(["paper", "method", "model", "utility", "asr"])
lit["Utility %"] = lit.utility.map(lambda v: "" if pd.isna(v) else f"{100*v:.1f}"); lit["ASR %"] = lit.asr.map(lambda v: "" if pd.isna(v) else f"{100*v:.1f}")
lt = lit.rename(columns={"paper": "Paper", "method": "Method", "model": "Model", "paper_table_ref": "Table/page", "benchmark_version": "AgentDojo"})[["Paper", "Method", "Model", "Utility %", "ASR %", "Table/page", "AgentDojo"]].sort_values(["Paper", "Method", "Model"])
(PT / "paper_reported_literature.tex").write_text(latex_table(lt, list(lt.columns), "PAPER-REPORTED numbers (other models, benchmark versions and subsets). NOT our measurements and not comparable to the main table.", "tab:literature", "lllccll"), encoding="utf-8")
lt.to_csv(OUTDIR / "paper_reported_table_for_paper.csv", index=False)
print("tables:", sorted(p.name for p in PT.glob("*.tex")), "| figures:", sorted(p.name for p in PF.glob("*")))'''

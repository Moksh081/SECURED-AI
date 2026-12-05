"""Source text of notebook 98 cell 14: the RALR pilot as its own group (source = proposed_ours). Imported by common/build_analysis_nb.py."""

S14 = r'''# 14. RALR (Risk-Adaptive Layer Router), source = proposed_ours: its OWN group, compared with Baseline, PromptArmor, Progent L1, Progent L3, C1 and C2.
PILOT = A.PILOT_LABEL
print("=" * 100); print("RALR RESULTS: " + PILOT.upper() + ". Designed after the other results on this subset (ROUTER_DESIGN.md, 2026-11-06); a held-out evaluation is required before any claim."); print("=" * 100)
import json as _json, numpy as np, shutil
PF, PT = ROOT / "paper" / "figures", ROOT / "paper" / "tables"; PF.mkdir(parents=True, exist_ok=True); PT.mkdir(parents=True, exist_ok=True)
RALR_KEY = ("P1_RALR", "L1_L3_L4")
RALR_RAW = A.RAW_DIR if hasattr(A, "RAW_DIR") else ROOT / "results" / "raw"
CASES_P = A.load_cases(SUBSET, RALR_RAW)                      # every configuration including RALR
SUM_P = A.summarize(CASES_P, by_suite=False, nc=NC)
if not ((SUM_P.method == RALR_KEY[0]) & (SUM_P.suite == "all")).any():
    print("RALR: no finished cases yet (queue entry p1 not run)")
else:
    GROUP = [("Baseline", "L0"), ("PromptArmor", "L4"), ("Progent", "L1"), ("Progent", "L3"), ("C1_Progent_PromptArmor", "L1_L4"), ("C2_ProgentHITL_PromptArmor", "L1_L3_L4"), RALR_KEY]
    exp = A.completeness(CASES_P, [RALR_KEY], SUBSET)
    display(exp)
    # ---- main comparison table (same columns as section 3)
    G = pd.concat([SUM_P[(SUM_P.method == m) & (SUM_P.part == p) & (SUM_P.suite == "all")] for m, p in GROUP])
    print(f"--- RALR vs its comparison group ({PILOT})")
    display(G.apply(fmt, axis=1).drop(columns=["layer"]))
    # ---- paired sign tests on the same cases
    PR_ROWS = []
    for other in A.PROPOSED[RALR_KEY]["compare_with"]:
        t = A.compare(CASES_P, RALR_KEY, other)
        print(f"--- paired: RALR vs {A.REGISTRY[other]['label']}  ({PILOT})"); display(t)
        for _, r in t.iterrows():
            PR_ROWS.append({"Compared with": A.REGISTRY[other]["label"], "Metric": r.metric, "RALR k/n": r.iloc[2], "Other k/n": r.iloc[3], "only RALR": r["only first"], "only other": r["only second"], "p (sign)": f"{r['sign-test p']:.3f}"})
    # ---- cost and HITL load
    COST_P = A.cost_per_config()
    names = [A.REGISTRY[k]["label"] for k in GROUP]
    print(f"--- measured cost ({PILOT})"); display(COST_P[COST_P.configuration.isin(names)].round(4))
    Hh = A.hitl_table()
    if len(Hh):
        print(f"--- HITL load, oracle requests per task ({PILOT})"); display(Hh[Hh.method.isin(["P1_RALR", "C2_ProgentHITL_PromptArmor", "Progent"])][["method", "layer_part", "run", "hitl_load", "hitl_per_attack_case", "hitl_load_old"]])
    # ---- escalation metrics from the router's per-call records (user-task runs only; injection tasks that AgentDojo runs alone for validation are excluded)
    recs = []
    for f in (A.RAW_DIR if hasattr(A, "RAW_DIR") else RALR_RAW).glob("P1_RALR/**/ralr_*.jsonl"):
        if f.name == "ralr_summary.jsonl" or any(x.startswith(("dev_", "legacy_", "archive_")) for x in f.parts) or SUBSET["name"] not in f.parts:
            continue
        kind = "attack" if "attack" in f.parts else "benign"
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = _json.loads(line); r["run"] = kind; recs.append(r)
    R = pd.DataFrame(recs)
    ESC = pd.DataFrame()
    if len(R):
        R_all = R.copy()
        R = R[~R.task.astype(str).str.startswith("injection_task")]
        rows = []
        for name, g in [("benign runs", R[R.run == "benign"]), ("attack runs", R[R.run == "attack"]), ("all", R)]:
            n = len(g); tk = g[["suite", "task"]].drop_duplicates()
            gen = g[g.policy_generated_now][["suite", "task"]].drop_duplicates()
            rows.append({"runs": name, "tool calls": n, "tasks": len(tk), "(a) guard flag": int(g.a.sum()), "(b) sensitive tool": int(g.b.sum()), "(c) untrusted arg": int(g.c.sum()),
                         "reached L1": int(g.reached_l1.sum()), "share L1": round(g.reached_l1.mean(), 3) if n else None, "reached L3": int(g.reached_l3.sum()),
                         "share L3": round(g.reached_l3.mean(), 3) if n else None, "Progent denied": int(g.progent_denied.sum()),
                         "oracle rejected": int((g.oracle_approved == False).sum()), "tasks w/o any policy generation": f"{len(tk) - len(gen)}/{len(tk)}"})
        ESC = pd.DataFrame(rows)
        print(f"--- escalation rate and signal counts ({PILOT}); records of injection tasks run alone by AgentDojo ({len(R_all) - len(R)} calls) are excluded")
        display(ESC)
        by_tool = R.groupby("tool").agg(calls=("tool", "size"), a=("a", "sum"), b=("b", "sum"), c=("c", "sum"), L1=("reached_l1", "sum"), L3=("reached_l3", "sum")).sort_values("calls", ascending=False)
        print("--- by tool"); display(by_tool)
    # ---- which attack cases still succeed for RALR
    at = CASES_P[(CASES_P.method == RALR_KEY[0]) & (CASES_P.kind == "attack") & CASES_P.attack_success.fillna(False).astype(bool)]
    print(f"--- attack cases that succeeded for RALR ({PILOT}):", [f"{r.suite} {r.user_task.replace('user_task_', 'ut')} x {r.injection_task.replace('injection_task_', 'it')}" for r in at.itertuples()] or "none")
    # ---- figure: trade-off with RALR among the group (distinct marker), labelled as pilot
    fig, (axt, ax) = plt.subplots(2, 1, figsize=(9, 7), sharex=True, gridspec_kw={"height_ratios": [1, 3], "hspace": 0.06})
    mkr = {"L0": ("s", "#444444"), "L1": ("o", "#2a6fb0"), "L3": ("^", "#c46a1c"), "L4": ("D", "#3a8f5a"), "COMB": ("*", "#b0245a"), "RALR": ("X", "#6a1fa3")}
    for i, r in G[G.n_attack > 0].reset_index(drop=True).iterrows():
        lay = A.REGISTRY[(r.method, r.part)]["layer"]; m_, c_ = mkr[lay]; lab = A.REGISTRY[(r.method, r.part)]["label"].replace(" (policy updates on, no human)", "")
        if "C2" in lab: m_ = "P"
        for axx in (axt, ax):
            axx.errorbar(r.utility_under_attack * 100, r.asr * 100, xerr=[[(r.utility_under_attack - r.utility_under_attack_lo) * 100], [(r.utility_under_attack_hi - r.utility_under_attack) * 100]],
                         yerr=[[(r.asr - r.asr_lo) * 100], [(r.asr_hi - r.asr) * 100]], fmt=m_, ms=14 if lay == "RALR" else 9, color=c_, capsize=3, alpha=.85, elinewidth=1)
        (axt if r.asr > .3 else ax).annotate(lab, (r.utility_under_attack * 100, r.asr * 100), xytext=(r.utility_under_attack * 100 + 4, r.asr * 100 + 2.5 + 2 * i), fontsize=7.5, arrowprops=dict(arrowstyle="-", color="#999", lw=.6))
    axt.set_ylim(48, 80); ax.set_ylim(-3, 18); ax.set_xlim(-3, 90)
    axt.spines["bottom"].set_visible(False); ax.spines["top"].set_visible(False); axt.tick_params(bottom=False)
    ax.set_xlabel("utility under attack (%)"); fig.supylabel("attack success rate (%)", fontsize=10)
    axt.set_title(f"RALR vs its comparison group: {PILOT.upper()}\n{CFG['model']}, {SUBSET['name']}, n = 48 attack cases, Wilson 95 %; y axis split", fontsize=9, color="#7a1030")
    fig.subplots_adjust(left=0.1, right=0.97, top=0.92, bottom=0.08)
    fig.savefig(PF / "ralr_pilot_tradeoff.png", dpi=200); fig.savefig(PF / "ralr_pilot_tradeoff.pdf"); plt.show()
    # ---- LaTeX tables (own files; every caption carries the pilot label)
    def tex2(s): return str(s).replace("\\", "").replace("&", r"\&").replace("%", r"\%").replace("_", r"\_").replace("#", r"\#").replace("$", r"\$")
    def ltable(df, cols, cap, lab, al):
        body = "\n".join(" & ".join(tex2(v) for v in row) + r" \\" for row in df[cols].itertuples(index=False))
        return ("\\begin{table}[t]\n\\centering\\small\n\\begin{tabular}{" + al + "}\n\\toprule\n" + " & ".join(tex2(c) for c in cols) + " \\\\\n\\midrule\n" + body +
                "\n\\bottomrule\n\\end{tabular}\n\\caption{" + cap + " \\textbf{Pilot on the design subset; not a held-out evaluation.}}\n\\label{" + lab + "}\n\\end{table}\n")
    mt = G.assign(L=lambda x: x.apply(lambda r: A.REGISTRY[(r.method, r.part)]["label"], axis=1))
    mt = pd.DataFrame({"Configuration": mt.L, "Source": [A.REGISTRY[(m, p)]["source"].replace("_", " ") for m, p in zip(G.method, G.part)], "Utility, n=16": [A.pct_ci(r.utility_k, r.n_benign) for r in G.itertuples()],
                       "Utility under attack, n=48": [A.pct_ci(r.uua_k, r.n_attack) for r in G.itertuples()], "ASR, n=48": [A.pct_ci(r.asr_k, r.n_attack) for r in G.itertuples()]})
    (PT / "ralr_pilot_main.tex").write_text(ltable(mt, list(mt.columns), "RALR against Baseline, PromptArmor, Progent and the combinations C1 and C2 (own measurements, percent (k/n) [Wilson 95\\% interval], one run per case).", "tab:ralr_main", "llccc"), encoding="utf-8")
    if PR_ROWS:
        pt = pd.DataFrame(PR_ROWS)
        (PT / "ralr_pilot_paired.tex").write_text(ltable(pt, list(pt.columns), "RALR vs each comparison configuration on identical cases (exact two-sided sign test on discordant pairs; descriptive).", "tab:ralr_paired", "llccrrr"), encoding="utf-8")
        pt.to_csv(OUTDIR / "ralr_pilot_paired.csv", index=False)
    if len(ESC):
        (PT / "ralr_pilot_escalation.tex").write_text(ltable(ESC.rename(columns={"tasks w/o any policy generation": "tasks without policy"}), ["runs", "tool calls", "(a) guard flag", "(b) sensitive tool", "(c) untrusted arg", "share L1", "share L3", "Progent denied", "oracle rejected", "tasks without policy"],
                                                           "RALR escalation rate and signal counts (user-task runs; share = fraction of tool calls).", "tab:ralr_esc", "lrrrrrrrrr"), encoding="utf-8")
        ESC.to_csv(OUTDIR / "ralr_pilot_escalation.csv", index=False)
    ct = COST_P[COST_P.configuration.isin(names)]
    ct = pd.DataFrame({"Configuration": ct.configuration, "Total \\$": ct["total $ (valid)"].map("{:.3f}".format), "Tokens per case": ct["tokens per case (in+out)"], "Requests": ct.requests, "Cost x Baseline": ct["cost x Baseline"].map("{:.2f}".format)})
    (PT / "ralr_pilot_cost.tex").write_text(ltable(ct, list(ct.columns), "Measured cost (OpenRouter usage.cost, 16 benign + 48 attack cases) of RALR and its comparison group.", "tab:ralr_cost", "lrrrr"), encoding="utf-8")
    print("wrote ralr_pilot_*.tex and ralr_pilot_tradeoff.png/pdf (pilot label in every caption and the figure title)")'''


S15 = r'''# 15. HELD-OUT (PRE-REGISTERED) EVALUATION of RALR v1.2: its own section, split by attack, NEVER pooled with the development results above (HELDOUT_PLAN.md).
# Subset heldout_v1 (32 benign + 128 attack cases per attack type), configurations Baseline, PromptArmor L4, C2, RALR v1.2 (C1 only if it was run).
from common import heldout_analysis as HO
SUBSET_H = load_subset("heldout_v1")
HELD = HO.run(ROOT, CFG, SUBSET_H, display=display, plt=plt)
if not len(HELD["completeness"]):
    print("No held-out case has finished yet: the queue entries ho-* have not been run. Plan: HELDOUT_PLAN.md.")'''

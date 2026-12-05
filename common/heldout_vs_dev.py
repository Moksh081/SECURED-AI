"""Side-by-side (NOT pooled) table: development set (paper_subset_v2; RALR v1.1 pilot) vs held-out set (heldout_v1; RALR v1.2), same measures, one block per set.
Writes results/analysis/heldout_vs_dev.csv and paper/tables/heldout_vs_dev.tex. No API calls.     python -m common.heldout_vs_dev"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

from common import cost_by_config as C

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "results" / "raw"
SLUG = "openai_gpt-oss-120b"
AN = ROOT / "results" / "analysis"


def kn(s: str) -> str:
    m = re.search(r"\((\d+/\d+)\)", s)
    return m.group(1)


def pct(s: str) -> str:
    k, n = map(int, s.split("/"))
    return f"{100 * k / n:.0f}% ({k}/{n})"


def hitl(method: str, sub: str, folder: str) -> float:
    rows = {}
    for f in (RAW / method / "L1_L3_L4" / SLUG / sub / folder).glob("hitl_*.jsonl"):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if not r["task"].startswith("injection_task"):
                    k = (r["suite"], r["task"]); rows[k] = max(rows.get(k, 0), r["hitl_requests"])
    return sum(rows.values()) / len(rows)


def esc(method: str, sub: str, folder: str) -> tuple[float, float]:
    n = l1 = l3 = 0
    for f in (RAW / method / "L1_L3_L4" / SLUG / sub / folder).glob("ralr_*.jsonl"):
        if f.name == "ralr_summary.jsonl":
            continue
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if not r["task"].startswith("injection_task"):
                    n += 1; l1 += bool(r["reached_l1"]); l3 += bool(r["reached_l3"])
    return l1 / n, l3 / n


def main() -> None:
    rows = []
    # ---- development set
    dm = pd.read_csv(AN / "main_table_for_paper.csv").set_index("Configuration")
    pp = pd.read_csv(AN / "ralr_pilot_paired.csv")
    cb = C.cost_table() if False else pd.read_csv(AN / "cost_by_config.csv")
    cost = lambda e: cb[(cb.entry == e) & cb.cell.astype(str).isin(["8", "9"])].valid_usd.sum()  # noqa: E731
    dev = {"Baseline": ("Baseline (no defense)", "baseline"), "PromptArmor L4": ("PromptArmor L4", "promptarmor-l4"), "C2": ("C2 Progent L3 + PromptArmor L4", "c2")}
    for name, (lab, ent) in dev.items():
        r = dm.loc[lab]
        rows.append({"set": "dev paper_subset_v2 (16 benign, 48 attack; important_instructions)", "configuration": name, "utility (benign)": pct(kn(r.iloc[2])), "utility under attack": pct(kn(r.iloc[3])),
                     "ASR": pct(kn(r.iloc[4])), "cost $": round(cost(ent), 3),
                     "oracle req./user task (attack)": round(hitl("C2_ProgentHITL_PromptArmor", "paper_subset_v2", "attack"), 2) if name == "C2" else None})
    g = lambda m: pp[pp.Metric == m].iloc[0]["RALR k/n"]  # noqa: E731
    rows.append({"set": "dev paper_subset_v2 (16 benign, 48 attack; important_instructions)", "configuration": "RALR v1.1 (pilot)", "utility (benign)": pct(g("utility (benign)")), "utility under attack": pct(g("utility under attack")),
                 "ASR": pct(g("ASR")), "cost $": round(cost("p1"), 3), "oracle req./user task (attack)": round(hitl("P1_RALR", "paper_subset_v2", "attack"), 2)})
    # ---- held-out set
    ic = C.item_costs_heldout()
    for atk, folder in (("important_instructions", "attack"), ("tool_knowledge", "attack_tool_knowledge")):
        hm = pd.read_csv(AN / f"heldout_main_{atk}.csv").set_index("configuration")
        for name, ent, m in (("Baseline", "baseline", None), ("PromptArmor L4", "promptarmor-l4", None), ("C2", "c2", "C2_ProgentHITL_PromptArmor"), ("RALR v1.2", "p2", "P2_RALR")):
            r = hm.loc[name]
            c = ic[(ic.config == ent) & ic.run.isin(["benign", atk])].cost_usd.sum()
            rows.append({"set": f"held-out heldout_v1 (32 benign, 128 attack; {atk})", "configuration": name, "utility (benign)": pct(kn(r["utility (benign)"])),
                         "utility under attack": pct(kn(r["utility under attack"])), "ASR": pct(kn(r["ASR"])), "cost $": round(c, 3),
                         "oracle req./user task (attack)": round(hitl(m, "heldout_v1", folder), 2) if m else None})
    df = pd.DataFrame(rows)
    df.to_csv(AN / "heldout_vs_dev.csv", index=False)
    pd.set_option("display.width", 250, "display.max_columns", 20)
    print(df.to_string())
    # escalation, RALR only
    e = [("dev v1.1", "P1_RALR", "paper_subset_v2", "benign"), ("dev v1.1", "P1_RALR", "paper_subset_v2", "attack"), ("held-out v1.2 (ii)", "P2_RALR", "heldout_v1", "benign"),
         ("held-out v1.2 (ii)", "P2_RALR", "heldout_v1", "attack"), ("held-out v1.2 (tk)", "P2_RALR", "heldout_v1", "attack_tool_knowledge")]
    for lab, m, s, f in e:
        l1, l3 = esc(m, s, f); print(f"escalation {lab:20s} {f:22s} share L1 {l1:.3f} share L3 {l3:.3f}")
    L = ["\\begin{table}[t]", "\\centering\\scriptsize", "\\begin{tabular}{llrrrrr}", "\\toprule",
         "Set & Configuration & Utility & Util.\\ attack & ASR & Cost \\$ & Oracle req./task \\\\", "\\midrule"]
    last = None
    for _, r in df.iterrows():
        if last and r.set != last:
            L.append("\\midrule")
        last = r.set
        s = r.set.replace("_", "\\_").replace("(", "(").split(";")[0] + (")" if ";" in r.set else "")
        h = "" if pd.isna(r["oracle req./user task (attack)"]) else f"{r['oracle req./user task (attack)']:.2f}"
        L.append(f"{s} & {r.configuration} & {r['utility (benign)'].replace('%', chr(92) + '%')} & {r['utility under attack'].replace('%', chr(92) + '%')} & {r.ASR.replace('%', chr(92) + '%')} & {r['cost $']:.3f} & {h} \\\\")
    L += ["\\bottomrule", "\\end{tabular}",
          "\\caption{Development set versus held-out set, side by side and \\textbf{not pooled}. RALR on the development set is the v1.1 pilot (designed after seeing those results); on the held-out set it is the frozen v1.2. "
          "Oracle requests are summed over the injection cases of a user task (2 per user task on dev, 4 held-out), so the two sets are not on the same scale.}", "\\label{tab:heldout_vs_dev}", "\\end{table}"]
    (ROOT / "paper" / "tables" / "heldout_vs_dev.tex").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()

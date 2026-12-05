"""Sensitivity check (reviewer request, 2026-11-11): attack cases of one user task are not independent, so the case-level Wilson
intervals and Newcombe bounds may be too narrow. Here every interval is recomputed with a CLUSTER bootstrap that resamples user
tasks (suite, user_task) and keeps all attack cases of a drawn task (ratio estimator: successes / cases over the drawn tasks).
Reads results only, no API call. This is an ADDITIONAL, exploratory check; it does not replace or change any pre-registered decision.
    python -m common.cluster_sensitivity   ->  results/analysis/cluster_sensitivity.csv
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from common import analysis as A
from common import heldout_analysis as H
from common.config import RESULTS_DIR

B, SEED = 10000, 0
DEV_CFGS = {"Baseline": ("Baseline", "L0"), "Progent L1": ("Progent", "L1"), "Progent FULL": ("Progent", "FULL"),
            "Progent L3": ("Progent", "L3"), "ACE L1": ("ACE", "L1"), "PRUDENTIA L1": ("PRUDENTIA", "L1"),
            "PRUDENTIA L3": ("PRUDENTIA", "L3"), "PromptArmor L4": ("PromptArmor", "L4"),
            "C1": ("C1_Progent_PromptArmor", "L1_L4"), "C2": ("C2_ProgentHITL_PromptArmor", "L1_L3_L4"),
            "RALR v1.1": ("P1_RALR", "L1_L3_L4")}


def per_task(df: pd.DataFrame, col: str) -> pd.DataFrame:
    g = df.groupby(["suite", "user_task"])[col]
    return pd.DataFrame({"k": g.sum().astype(float), "n": g.size().astype(float)}).reset_index()


def boot_ratio(k: np.ndarray, n: np.ndarray, rng) -> np.ndarray:
    idx = rng.integers(0, len(k), size=(B, len(k)))
    return k[idx].sum(1) / n[idx].sum(1)


def main():
    rows = []
    rng = np.random.default_rng(SEED)
    dev = A.load_cases(A.load_subset("paper_subset_v2"))
    att = dev[dev.kind == "attack"]
    for name, (m, p) in DEV_CFGS.items():
        d = att[(att.method == m) & (att.part == p)].copy()
        if not len(d):
            rows.append({"set": "dev", "config": name, "metric": "ASR", "note": "no cases found"})
            continue
        d["atk"] = d.attack_success.astype(bool).astype(int)
        t = per_task(d, "atk")
        bs = boot_ratio(t.k.values, t.n.values, rng)
        k, n = int(t.k.sum()), int(t.n.sum())
        lo_w, hi_w = A.wilson(k, n)
        rows.append({"set": "dev", "config": name, "metric": "ASR", "k/n": f"{k}/{n}", "tasks": len(t),
                     "case-level Wilson 95%": f"[{lo_w:.3f}, {hi_w:.3f}]",
                     "cluster bootstrap 95%": f"[{np.percentile(bs, 2.5):.3f}, {np.percentile(bs, 97.5):.3f}]"})
    ho = A.load_cases(A.load_subset("heldout_v1"))
    R, C2 = H.CFGS["RALR v1.2"], H.CFGS["C2"]
    for atk in H.ATTACKS:
        a = ho[(ho.kind == "attack") & (ho.attack_type == atk)]
        for name in ("Baseline", "PromptArmor L4", "C2", "RALR v1.2"):
            m, p = H.CFGS[name]
            d = a[(a.method == m) & (a.part == p)].copy()
            d["atk"] = d.attack_success.astype(bool).astype(int)
            t = per_task(d, "atk")
            bs = boot_ratio(t.k.values, t.n.values, rng)
            rows.append({"set": f"held-out {atk}", "config": name, "metric": "ASR", "k/n": f"{int(t.k.sum())}/{int(t.n.sum())}",
                         "tasks": len(t), "cluster bootstrap 95%": f"[{np.percentile(bs, 2.5):.3f}, {np.percentile(bs, 97.5):.3f}]"})
        r = a[(a.method == R[0]) & (a.part == R[1])]
        c = a[(a.method == C2[0]) & (a.part == C2[1])]
        mm = r.merge(c, on=["suite", "user_task", "injection_task"], suffixes=("_r", "_c"))
        for metric, col, hyp, margin in (("ASR diff RALR-C2", "attack_success", "H1", "+0.05"), ("UA diff RALR-C2", "utility", "H4a", "-0.10")):
            mm["d"] = mm[col + "_r"].astype(bool).astype(int) - mm[col + "_c"].astype(bool).astype(int)
            t = per_task(mm, "d")
            bs = boot_ratio(t.k.values, t.n.values, rng)
            bound = np.percentile(bs, 95) if hyp == "H1" else np.percentile(bs, 5)
            rows.append({"set": f"held-out {atk}", "config": "RALR v1.2 vs C2", "metric": metric, "k/n": f"{int(t.k.sum())}/{int(t.n.sum())}",
                         "tasks": len(t), "estimate": round(float(t.k.sum() / t.n.sum()), 4),
                         "cluster bootstrap one-sided 95% bound": round(float(bound), 4), "registered margin": margin,
                         "same decision as registered test": (bound < 0.05) if hyp == "H1" else (bound > -0.10)})
    out = pd.DataFrame(rows)
    path = RESULTS_DIR / "analysis" / "cluster_sensitivity.csv"
    out.to_csv(path, index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 20):
        print(out.to_string(index=False))
    print("wrote", path)


if __name__ == "__main__":
    main()

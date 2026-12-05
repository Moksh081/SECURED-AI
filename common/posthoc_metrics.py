"""Post-hoc, NON-registered descriptive metrics on the held-out set (heldout_v1), computed from stored logs only (no API calls).

Sources (all own measurements):
- per-user-task HITL records  results/raw/<method>/<part>/<model>/heldout_v1/<run>/hitl_<suite>.jsonl   (C2, RALR v1.2)
- RALR router log per tool call results/raw/P2_RALR/.../heldout_v1/<run>/ralr_<suite>.jsonl
- measured cost per queue item  common.cost_by_config.item_costs_heldout()  (OpenRouter usage.cost)
- utility and wall-clock runtime results/heldout_v1/<attack>/<config>.csv  (suite = "all" rows)
Injection tasks that AgentDojo runs alone are excluded everywhere. Output: results/analysis/posthoc_metrics.csv
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import pandas as pd

from common import cost_by_config as C

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "results" / "raw"
MODEL = "openai_gpt-oss-120b"
SUB = "heldout_v1"
RUNS = {"benign": "benign", "important_instructions": "attack", "tool_knowledge": "attack_tool_knowledge"}
CFG = {  # name: (raw folder, part, csv stem, cost key)
    "Baseline": ("Baseline", "L0", "Baseline_L0", "baseline"),
    "PromptArmor L4": ("PromptArmor", "L4", "PromptArmor_L4", "promptarmor-l4"),
    "C2": ("C2_ProgentHITL_PromptArmor", "L1_L3_L4", "C2_ProgentHITL_PromptArmor_L1_L3_L4", "c2"),
    "RALR v1.2": ("P2_RALR", "L1_L3_L4", "P2_RALR_L1_L3_L4", "p2"),
}
N_BEN, N_ATK = 32, 128


def hitl_records(cfg: str, run: str) -> list[dict]:
    m, p, _, _ = CFG[cfg]
    best: dict = {}
    for f in (RAW / m / p / MODEL / SUB / RUNS[run]).glob("hitl_*.jsonl"):
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if str(r["task"]).startswith("injection_task"):
                continue
            k = (r["suite"], r["task"])  # one record per user task (summed over its attack cases) + a cached 0-request second pass: keep the max
            if k not in best or r["hitl_requests"] > best[k]["hitl_requests"]:
                best[k] = r
    return list(best.values())


def router(run: str) -> pd.DataFrame:
    rows = []
    for f in (RAW / "P2_RALR" / "L1_L3_L4" / MODEL / SUB / RUNS[run]).glob("ralr_*.jsonl"):
        if f.name == "ralr_summary.jsonl":
            continue
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if not str(r["task"]).startswith("injection_task"):
                    rows.append(r)
    return pd.DataFrame(rows)


def csv_all(cfg: str, attack: str) -> dict:
    stem = CFG[cfg][2]
    out = {}
    for r in csv.DictReader(open(ROOT / "results" / SUB / attack / f"{stem}_{MODEL}.csv", encoding="utf-8")):
        if r["suite"] != "all":
            continue
        if r["utility"]:
            out["ben_util"], out["ben_rt"] = float(r["utility"]), float(r["runtime_sec"] or "nan")
        if r["utility_under_attack"]:
            out["ua"], out["atk_rt"] = float(r["utility_under_attack"]), float(r["runtime_sec"] or "nan")
    return out


def main() -> list[dict]:
    rows: list[dict] = []
    ic = C.item_costs_heldout()

    # 1) approval precision (share of oracle requests that were rejected)
    for cfg in ("C2", "RALR v1.2"):
        for run in RUNS:
            dec = [d for r in hitl_records(cfg, run) for d in r.get("decisions", [])]
            req = sum(r["hitl_requests"] for r in hitl_records(cfg, run))
            rej = sum(1 for d in dec if d["approved"] is False)
            rows.append({"metric": "approval_precision", "config": cfg, "run": run, "requests": req, "decisions_logged": len(dec),
                         "rejected": rej, "approved": len(dec) - rej, "value": round(rej / len(dec), 3) if dec else None})

    # 2) cost per case and utility per dollar (benign run + each attack run)
    for cfg in CFG:
        key = CFG[cfg][3]
        sub = ic[ic.config == key]
        for attack in ("important_instructions", "tool_knowledge"):
            u = {**csv_all(cfg, "important_instructions"), **csv_all(cfg, attack)}  # the benign run is shared and stored with important_instructions
            if attack == "tool_knowledge":
                u.update({k: v for k, v in csv_all(cfg, attack).items()})
            cb, ca = float(sub[sub.run == "benign"].cost_usd.sum()), float(sub[sub.run == attack].cost_usd.sum())
            rb, ra = int(sub[sub.run == "benign"].requests.sum()), int(sub[sub.run == attack].requests.sum())
            sb, sa = round(u["ben_util"] * N_BEN), round(u["ua"] * N_ATK)
            rows.append({"metric": "cost_and_efficiency", "config": cfg, "run": attack, "benign_cost_usd": round(cb, 4), "attack_cost_usd": round(ca, 4),
                         "usd_per_benign_case": round(cb / N_BEN, 5), "usd_per_attack_case": round(ca / N_ATK, 5),
                         "benign_successes": sb, "attack_run_successes": sa,
                         "usd_per_successful_attack_case": round(ca / sa, 5) if sa else None,
                         "llm_requests_per_benign_case": round(rb / N_BEN, 2), "llm_requests_per_attack_case": round(ra / N_ATK, 2),
                         "runtime_s_per_benign_case": round(u["ben_rt"] / N_BEN, 1), "runtime_s_per_attack_case": round(u["atk_rt"] / N_ATK, 1)})

    # 3) guard flags in benign runs (no injection present, so every flag is a false positive at task level) and 4) lazy policy
    for run in RUNS:
        g = router(run)
        tasks = g[["suite", "task"]].drop_duplicates()
        flagged = g[g.a][["suite", "task"]].drop_duplicates()
        n_runs = N_BEN if run == "benign" else N_ATK
        pol = int(g.policy_generated_now.sum())  # set once per run, at the first escalation
        per_task = g.groupby(["suite", "task"]).policy_generated_now.sum()
        rows.append({"metric": "router", "config": "RALR v1.2", "run": run, "tool_calls": len(g), "user_tasks_in_log": len(tasks),
                     "user_tasks_with_guard_flag": len(flagged), "calls_with_a": int(g.a.sum()),
                     "runs_with_policy": pol, "runs": n_runs, "runs_without_policy": n_runs - pol,
                     "max_policy_generations_per_task": int(per_task.max()),
                     # attack logs do not identify the injection run and show more policy generations per user task than runs (up to 11 for 4 runs),
                     # so the share of runs without a policy is only reported for benign runs (one run per task, max 1 generation)
                     "value": round((n_runs - pol) / n_runs, 3) if int(per_task.max()) <= (1 if run == "benign" else 4) else None})
    pd.DataFrame(rows).to_csv(ROOT / "results" / "analysis" / "posthoc_metrics.csv", index=False)
    return rows


if __name__ == "__main__":
    for r in main():
        print(r)

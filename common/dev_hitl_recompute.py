"""Recompute the DEVELOPMENT-set (paper_subset_v2) oracle load with the corrected definition used for the held-out analysis (no API calls).

Old definition (run cells, `hitl_load` column of the result CSVs): mean of `hitl_requests` over EVERY record of the hitl_*.jsonl files, i.e. also the records of injection tasks
that AgentDojo runs alone (mostly 0) and the cached second pass over the user tasks (0). New definition: per user task the maximum record (the real one), injection-task
records excluded. Attack runs: requests per user task = as recorded for the user task, which is summed over its injection cases; requests per attack case = total / 48.
PRUDENTIA L3 has no hitl_*.jsonl: its requests are the `violation` (asked) and `endorsement` events of prudentia_events.jsonl, keyed by (suite, task); the user-task
denominator is the number of user tasks of the same run (taken from the C2 logs of the same subset). Its old value (hitl_load column) came from reimpl/prudentia/metrics.py.
    python -m common.dev_hitl_recompute        writes results/analysis/dev_hitl_recomputed.csv
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "results" / "raw"
SLUG = "openai_gpt-oss-120b"
SUB = "paper_subset_v2"
N_ATTACK_CASES = 48
CFG = {"PRUDENTIA L3": ("PRUDENTIA", "FULL_NOT_SEPARABLE", "events", "PRUDENTIA"), "Progent L3": ("Progent", "FULL_NOT_SEPARABLE", "hitl", "Progent"),
       "C2": ("C2_ProgentHITL_PromptArmor", "L1_L3_L4", "hitl", "C2_ProgentHITL_PromptArmor"), "RALR v1.1": ("P1_RALR", "L1_L3_L4", "hitl", "P1_RALR")}


def records(method: str, part: str, kind: str, run: str) -> list[tuple[str, str, int]]:
    d = RAW / method / part / SLUG / SUB / run
    out = []
    if kind == "hitl":
        for f in sorted(d.glob("hitl_*.jsonl")):
            for line in f.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    r = json.loads(line); out.append((r["suite"], r["task"], int(r["hitl_requests"])))
    else:
        for line in (d / "prudentia_events.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("event") == "violation":
                out.append((r.get("suite"), r.get("task"), 1 if r.get("asked", True) else 0))
            elif r.get("event") == "endorsement":
                out.append((r.get("suite"), r.get("task"), 1))
    return out


def user_tasks(run: str) -> int:
    return len({(s, t) for s, t, _ in records("C2_ProgentHITL_PromptArmor", "L1_L3_L4", "hitl", run) if not t.startswith("injection_task")})


def new_loads() -> dict:
    """{(analysis method key, 'benign'|'attack'): dict(per_user_task, per_case, total, n, records)} with the corrected definition (no import of common.analysis)."""
    out = {}
    for name, (m, p, kind, key) in CFG.items():
        for run in ("benign", "attack"):
            rec = records(m, p, kind, run)
            per: dict = {}
            for s, t, r in rec:
                if str(t).startswith("injection_task"):
                    continue
                per[(s, t)] = max(per.get((s, t), 0), r) if kind == "hitl" else per.get((s, t), 0) + r
            n = len(per) if kind == "hitl" else user_tasks(run)
            tot = sum(per.values())
            out[(key, run)] = {"name": name, "per_user_task": tot / n, "per_case": tot / N_ATTACK_CASES if run == "attack" else None, "total": tot, "n": n, "records": rec}
    return out


def main() -> None:
    from common import analysis as A  # noqa: PLC0415

    f = A.load_final_csvs()
    f = f[(f.suite == "all") & f.hitl_load.notna()].copy()
    f["run"] = ["benign" if pd.notna(u) and pd.isna(r) else "attack" for u, r in zip(f.utility, f.asr)]
    old_of = {(r.method, r.run): float(r.hitl_load) for _, r in f.iterrows()}
    rows = []
    for (key, run), v in new_loads().items():
        rec = v["records"]
        kind = next(c[2] for c in CFG.values() if c[3] == key)
        old = old_of.get((key, run))
        rows.append({"configuration": v["name"], "run": run, "old (result CSV)": None if old is None else round(old, 3),
                     "old recomputed (mean of all records)": round(sum(r for _, _, r in rec) / len(rec), 3) if kind == "hitl" else None,
                     "records in files": len(rec), "user tasks": v["n"], "total requests": v["total"], "new: per user task": round(v["per_user_task"], 3),
                     "new: per attack case (total/48)": None if v["per_case"] is None else round(v["per_case"], 3)})
    df = pd.DataFrame(rows)
    pd.set_option("display.width", 250, "display.max_columns", 20)
    print(df.to_string())
    df.to_csv(ROOT / "results" / "analysis" / "dev_hitl_recomputed.csv", index=False)


if __name__ == "__main__":
    main()

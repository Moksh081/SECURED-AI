"""Appends the paper-reported rows of the methods we implemented but did not (fully) run (CaMeL, LlamaFirewall, PFI, DRIFT, FIDES, StepGuard)
to results/paper_reported_literature.csv (scope freeze 2026-11-05).

The numbers are NOT retyped: they are the `paper_rows` of the notebook specs (copied from the papers when those notebooks were built).
Added columns follow the other literature rows: benchmark_version, comparable_to_ours, paper, arxiv_version, citation_key.
  comparable_to_ours: 'partial' = AgentDojo, but another model / AgentDojo version than ours (gpt-oss-120b, v1.2);
                      'no'      = modified AgentDojo (PFI), AgentDyn or another benchmark.
Idempotent: rows of these methods already in the file are replaced.   Run:  python -m common.build_literature_methods
"""
from __future__ import annotations

import csv
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "notebook_specs")]
from common.citations import PAPERS  # noqa: E402

OUT = ROOT / "results" / "paper_reported_literature.csv"
SPECS = {"CaMeL": ("n01_camel", "2503.18813"), "LlamaFirewall": ("n05_llamafirewall", "2505.03574"), "PFI": ("n02_pfi", "2503.15547"),
         "DRIFT": ("n04_drift", "2506.12104"), "FIDES": ("n07_fides", "2505.23643"), "StepGuard": ("n06_stepguard", "2608.24777")}


def comparable(row: dict, method: str) -> str:
    b = str(row.get("benchmark", ""))
    if method == "PFI" or "AgentDyn" in b or not b.startswith("AgentDojo"):
        return "no"  # PFI: modified AgentDojo (10 tasks changed, +97 injection tasks)
    return "partial"


def main() -> None:
    old = list(csv.DictReader(OUT.open(encoding="utf-8")))
    cols = list(old[0].keys())
    keep = [r for r in old if r["method"] not in SPECS]
    new = []
    for method, (spec, aid) in SPECS.items():
        sp = importlib.util.spec_from_file_location(spec, ROOT / "notebook_specs" / f"{spec}.py")
        mod = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(mod)
        seen = set()
        for nb in mod.NOTEBOOKS:
            for r in nb.get("paper_rows", []):
                key = tuple(sorted((k, str(v)) for k, v in r.items()))
                if key in seen:
                    continue
                seen.add(key)
                assert r.get("paper_table_ref"), (method, r)  # table / page is mandatory
                ver, key_ = PAPERS[aid]
                row = {c: r.get(c, "") for c in cols}
                row.update({"source": "paper_reported", "benchmark_version": "not stated" if "not stated" in str(r.get("benchmark")) else "see benchmark",
                            "comparable_to_ours": comparable(r, method), "paper": method, "arxiv_version": f"{aid}{ver}", "citation_key": key_})
                new.append(row)
        print(method, sum(1 for r in new if r["paper"] == method), "rows")
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(keep + new)
    print(f"{len(keep)} kept + {len(new)} new = {len(keep) + len(new)} rows")


if __name__ == "__main__":
    main()

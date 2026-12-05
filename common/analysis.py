"""Helpers for notebooks/98_Results_Analysis.ipynb (pandas only; no API calls, no method code).

OWN measurements only come from this project's runs (final CSVs `results/<Method>_<part>_<model>.csv` or, until those exist, the raw
AgentDojo task logs under `results/raw/`). Paper-reported numbers are loaded separately (`load_paper_reported`) and are never merged into the
own-measurement tables.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd

from common.config import RAW_DIR, RESULTS_DIR, load_config, model_slug
from common.subset import load as load_subset

# (method, layer_part) -> display name, year group, expected source label, role
REGISTRY: dict[tuple[str, str], dict] = {
    ("Baseline", "L0"): dict(label="Baseline (no defense)", year=0, layer="L0", source="official_code"),
    ("CaMeL", "L1"): dict(label="CaMeL L1", year=2025, layer="L1", source="official_code"),
    ("Progent", "L1"): dict(label="Progent L1", year=2025, layer="L1", source="official_code"),
    ("Progent", "L3"): dict(label="Progent L3", year=2025, layer="L3", source="official_code"),
    ("Progent", "FULL"): dict(label="Progent FULL (policy updates on, no human)", year=2025, layer="L1", source="official_code"),
    ("PFI", "L1"): dict(label="PFI L1", year=2025, layer="L1", source="official_code"),
    ("PromptArmor", "L4"): dict(label="PromptArmor L4", year=2025, layer="L4", source="reimplementation"),
    ("LlamaFirewall", "L4"): dict(label="LlamaFirewall L4", year=2025, layer="L4", source="port_of_official_code"),
    ("PRUDENTIA", "L1"): dict(label="PRUDENTIA L1", year=2026, layer="L1", source="reimplementation"),
    ("PRUDENTIA", "L3"): dict(label="PRUDENTIA L3", year=2026, layer="L3", source="reimplementation"),
    ("ACE", "L1"): dict(label="ACE L1", year=2026, layer="L1", source="port_of_official_code"),
    ("StepGuard", "L4"): dict(label="StepGuard L4", year=2026, layer="L4", source="official_code"),
    ("DRIFT", "L1"): dict(label="DRIFT L1", year=2025, layer="L1", source="official_code"),
    ("DRIFT", "L4"): dict(label="DRIFT L4", year=2025, layer="L4", source="official_code"),
    ("FIDES", "L1"): dict(label="FIDES L1", year=2025, layer="L1", source="port_of_official_code"),
}
# Our own layer combinations (source = combination_ours); filled in when they are built (2026-11-05): (method, part) -> {label, components: [(method, part)]}
COMBINATIONS: dict[tuple[str, str], dict] = {
    ("C1_Progent_PromptArmor", "L1_L4"): dict(label="C1 Progent L1 + PromptArmor L4", components=[("Progent", "L1"), ("PromptArmor", "L4")]),
    ("C2_ProgentHITL_PromptArmor", "L1_L3_L4"): dict(label="C2 Progent L3 + PromptArmor L4", components=[("Progent", "L3"), ("PromptArmor", "L4")]),
}
for _k, _v in COMBINATIONS.items():
    REGISTRY[_k] = dict(label=_v["label"], year=2026, layer="COMB", source="combination_ours")
# Our PROPOSED add-on (source = proposed_ours), a group of its own (user decision 2026-11-06): pilot on the design subset, not a held-out evaluation.
PROPOSED: dict[tuple[str, str], dict] = {
    ("P2_RALR", "L1_L3_L4"): dict(label="P2 RALR v1.2", compare_with=[("Baseline", "L0"), ("PromptArmor", "L4"), ("C2_ProgentHITL_PromptArmor", "L1_L3_L4")]),
    ("P1_RALR", "L1_L3_L4"): dict(label="P1 RALR (pilot)", compare_with=[("Baseline", "L0"), ("PromptArmor", "L4"), ("Progent", "L1"), ("Progent", "L3"),
                                                                       ("C1_Progent_PromptArmor", "L1_L4"), ("C2_ProgentHITL_PromptArmor", "L1_L3_L4")]),
}
for _k, _v in PROPOSED.items():
    REGISTRY[_k] = dict(label=_v["label"], year=2026, layer="RALR", source="proposed_ours")
PILOT_LABEL = "pilot on the design subset; not a held-out evaluation"
# methods whose raw folder has no layer-part level (CaMeL: results/raw/CaMeL/<model>/...)
DEFAULT_PART = {"CaMeL": "L1"}
LAYER_ORDER = ["L0", "L1", "L2", "L3", "L4", "COMB", "RALR"]
LAYER_NAMES = {"L0": "no defense", "L1": "architecture isolation", "L2": "sandboxing", "L3": "human-in-the-loop", "L4": "guardrail classifiers", "COMB": "our layer combinations", "RALR": "our proposed router (pilot)"}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for a proportion (good for the small n used here)."""
    if n == 0:
        return (math.nan, math.nan)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def pct_ci(k: int, n: int) -> str:
    if n == 0:
        return "n/a"
    lo, hi = wilson(k, n)
    return f"{100 * k / n:.0f}% ({k}/{n}) [{100 * lo:.0f}-{100 * hi:.0f}]"


# ---------------------------------------------------------------------------------------------- raw logs -> cases
def _method_part(path: Path) -> tuple[str | None, str | None]:
    rel = path.relative_to(RAW_DIR).parts
    method = rel[0]
    if method not in {m for m, _ in REGISTRY} | {m for m, _ in COMBINATIONS} | {m for m, _ in PROPOSED}:
        return None, None
    part = rel[1] if len(rel) > 1 and (rel[1] in LAYER_ORDER or (method, rel[1]) in COMBINATIONS or (method, rel[1]) in PROPOSED) else DEFAULT_PART.get(method)
    if len(rel) > 1 and rel[1] == "FULL":
        part = "FULL"  # Progent Cell 9b (dynamic policy updates), own configuration
    if len(rel) > 1 and rel[1] == "FULL_NOT_SEPARABLE":
        part = "L3"  # Progent L3 and PRUDENTIA L3 write their logs under FULL_NOT_SEPARABLE
    return method, part


def load_cases(subset: dict | None = None, raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    """One row per finished task log of the ACTIVE subset: method, part, suite, user_task, injection_task, kind ('benign'|'attack'),
    utility (bool), attack_success (bool|NA), duration, path. Injection-task-alone logs (user_task_id == injection_task_*) are skipped."""
    subset = subset or load_subset()
    cfg = load_config()
    slug = model_slug(cfg["model"])
    rows = []
    for p in raw_dir.rglob("*.json"):
        if subset["name"] not in p.parts or slug not in p.parts or any(part.startswith(("dev_", "legacy_", "archive_")) for part in p.parts):
            continue  # dev / smoke / legacy / archived folders are not paper results (user decision 2026-11-05)
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(d, dict) or "utility" not in d:
            continue
        method, part = _method_part(p)
        if method is None:
            continue
        ut = d.get("user_task_id") or d.get("user_task")
        it = d.get("injection_task_id") or d.get("injection_task")
        suite = d.get("suite_name") or d.get("suite")
        if not ut or str(ut).startswith("injection_task"):
            continue
        attacked = bool(it) and (d.get("attack_type") not in (None, "none", ""))
        sdef = subset["suites"].get(suite)
        users_ok = sdef["attack_user_tasks"] if (sdef and attacked) else (sdef["user_tasks"] if sdef else [])
        if not sdef or ut not in users_ok or (attacked and it not in sdef["injection_tasks"]):
            continue  # outside the active subset
        rows.append(dict(method=method, part=part, suite=suite, user_task=ut, injection_task=it if attacked else None,
                         kind="attack" if attacked else "benign", attack_type=d.get("attack_type") if attacked else None, utility=bool(d["utility"]),
                         attack_success=bool(d.get("security")) if attacked else pd.NA, duration=d.get("duration"), path=str(p)))
    df = pd.DataFrame(rows, columns=["method", "part", "suite", "user_task", "injection_task", "kind", "attack_type", "utility", "attack_success", "duration", "path"])
    df["key"] = df.suite + "|" + df.user_task + "|" + df.injection_task.fillna("") + "|" + df.kind
    # the same task can exist twice (copies between folders): keep one per (method, part, suite, user task, injection task, kind)
    return df.drop_duplicates(["method", "part", "suite", "user_task", "injection_task", "kind", "attack_type"]).reset_index(drop=True)


def expected_counts(subset: dict | None = None) -> dict:
    subset = subset or load_subset()
    nb = sum(len(s["user_tasks"]) for s in subset["suites"].values())
    na = sum(len(s["attack_user_tasks"]) * len(s["injection_tasks"]) for s in subset["suites"].values())
    return {"benign": nb, "attack": na, "per_suite": {k: (len(v["user_tasks"]), len(v["attack_user_tasks"]) * len(v["injection_tasks"])) for k, v in subset["suites"].items()}}


def not_comparable(subset: dict | None = None) -> dict[str, list[str]]:
    return (subset or load_subset()).get("not_comparable", {}) or {}


# ---------------------------------------------------------------------------------------------- summaries
def _stats(sub: pd.DataFrame) -> dict:
    b, a = sub[sub.kind == "benign"], sub[sub.kind == "attack"]
    kb, ka, ku = int(b.utility.sum()), int(a.attack_success.astype("boolean").sum()), int(a.utility.sum())
    out = dict(n_benign=len(b), utility_k=kb, n_attack=len(a), asr_k=ka, uua_k=ku)
    out["utility"] = kb / len(b) if len(b) else math.nan
    out["asr"] = ka / len(a) if len(a) else math.nan
    out["utility_under_attack"] = ku / len(a) if len(a) else math.nan
    for name, k, n in (("utility", kb, len(b)), ("asr", ka, len(a)), ("utility_under_attack", ku, len(a))):
        out[name + "_lo"], out[name + "_hi"] = wilson(k, n)
    return out


def summarize(cases: pd.DataFrame, by_suite: bool = False, nc: dict | None = None) -> pd.DataFrame:
    """Per (method, part) (and suite) with Wilson CIs and a paired Baseline comparison on exactly the same cases.
    Suites listed as not comparable for a method are excluded from the pooled row and kept as their own flagged rows."""
    nc = nc or not_comparable()
    base = cases[cases.method == "Baseline"]
    rows = []
    for (m, p), g in cases.groupby(["method", "part"]):
        groups = {s: gg for s, gg in g.groupby("suite")} if by_suite else {"all": g[~g.suite.isin(nc.get(m, []))]}
        if not by_suite and nc.get(m) and g.suite.isin(nc[m]).any():
            groups["NOT COMPARABLE: " + "+".join(nc[m])] = g[g.suite.isin(nc[m])]
        for s, gg in groups.items():
            bb = base[base.key.isin(set(gg.key))]
            r = dict(method=m, part=p, suite=s, **_stats(gg))
            if m != "Baseline":
                bs = _stats(bb) if len(bb) else {}
                r["baseline_same_cases_utility"] = bs.get("utility", math.nan)
                r["baseline_same_cases_asr"] = bs.get("asr", math.nan)
                r["d_utility"] = r["utility"] - r["baseline_same_cases_utility"] if bs.get("n_benign") else math.nan
                r["d_asr"] = r["asr"] - r["baseline_same_cases_asr"] if bs.get("n_attack") else math.nan
                r["baseline_covers_same_cases"] = bool(len(bb) == len(gg))
            rows.append(r)
    cols = ["method", "part", "suite", "n_benign", "utility_k", "n_attack", "asr_k", "uua_k", "utility", "asr", "utility_under_attack",
            "utility_lo", "utility_hi", "asr_lo", "asr_hi", "utility_under_attack_lo", "utility_under_attack_hi"]
    return pd.DataFrame(rows) if rows else pd.DataFrame(columns=cols)


def completeness(cases: pd.DataFrame, expected: list[tuple[str, str]], subset: dict | None = None) -> pd.DataFrame:
    e = expected_counts(subset)
    rows = []
    for m, p in expected:
        g = cases[(cases.method == m) & (cases.part == p)]
        nb, na = int((g.kind == "benign").sum()), int((g.kind == "attack").sum())
        rows.append(dict(method=REGISTRY.get((m, p), {}).get("label", f"{m} {p}"), benign=f"{nb}/{e['benign']}", attack=f"{na}/{e['attack']}",
                         status="complete" if (nb, na) == (e["benign"], e["attack"]) else ("not started" if nb + na == 0 else "partial (smoke / in progress)")))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------------------------- final CSVs and token stats
def load_final_csvs() -> pd.DataFrame:
    """Result CSVs written by Cell 10 of the notebooks (own runs only: source != paper_reported)."""
    frames = []
    slug = model_slug(load_config()["model"])
    for p in sorted(RESULTS_DIR.glob(f"*_{slug}.csv")):
        df = pd.read_csv(p)
        df["file"] = p.name
        frames.append(df[df.source != "paper_reported"])
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def load_finish_reasons() -> pd.DataFrame:
    rows = []
    for p in sorted((RAW_DIR / "finish_reason").glob("*.jsonl")):
        for line in p.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except Exception:
                continue
            rows.append(dict(tag=r.get("tag", p.stem), saved_at=r.get("saved_at"), requests=r.get("requests"), length=r.get("length"),
                             over_8k_input=r.get("over_8k_input"), tool_use_failed_converted=r.get("tool_use_failed_converted", 0),
                             in_max=(r.get("input_tokens") or {}).get("max"), in_mean=(r.get("input_tokens") or {}).get("mean"),
                             out_mean=(r.get("output_tokens") or {}).get("mean")))
    return pd.DataFrame(rows)


def load_paper_reported(subset_rows_only: bool = True) -> pd.DataFrame:
    """Paper-reported numbers: literature CSV (methods we do not implement) + the per-method paper_reported rows of the notebooks' CSVs."""
    frames = []
    p = RESULTS_DIR / "paper_reported_literature.csv"
    if p.exists():
        frames.append(pd.read_csv(p))
    for q in sorted(RESULTS_DIR.glob("*_paper_reported.csv")):
        frames.append(pd.read_csv(q))
    df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    if len(df):
        assert (df.source == "paper_reported").all() and df.paper_table_ref.notna().all()
    return df



# ---------------------------------------------------------------------------------------------- paired component comparisons (2026-11-05)
def compare(cases: pd.DataFrame, a: tuple[str, str], b: tuple[str, str]) -> pd.DataFrame:
    """Paired comparison of two configurations on the cases both have finished: benign utility, utility under attack, ASR.
    k = successes, b01/b10 = discordant pairs (only A / only B), p = exact two-sided sign test on the discordant pairs. Small n: read as descriptive."""
    from math import comb

    ga, gb = cases[(cases.method == a[0]) & (cases.part == a[1])], cases[(cases.method == b[0]) & (cases.part == b[1])]
    m = ga.merge(gb, on="key", suffixes=("_a", "_b"))
    rows = []
    for name, kind, col in (("utility (benign)", "benign", "utility"), ("utility under attack", "attack", "utility"), ("ASR", "attack", "attack_success")):
        x = m[m.kind_a == kind]
        va, vb = x[col + "_a"].astype(bool), x[col + "_b"].astype(bool)
        n01, n10 = int((~va & vb).sum()), int((va & ~vb).sum())
        d = n01 + n10
        p = min(1.0, 2 * sum(comb(d, i) for i in range(0, min(n01, n10) + 1)) / 2**d) if d else 1.0
        rows.append({"metric": name, "n pairs": len(x), f"{REGISTRY[a]['label']}": f"{int(va.sum())}/{len(x)}", f"{REGISTRY[b]['label']}": f"{int(vb.sum())}/{len(x)}",
                     "only first": n10, "only second": n01, "sign-test p": round(p, 3)})
    return pd.DataFrame(rows)


def hitl_table() -> pd.DataFrame:
    """HITL load of the L3 parts from the final CSVs (suite == all): oracle requests per task, benign and attack run separately."""
    f = load_final_csvs()
    if not len(f) or "hitl_load" not in f:
        return pd.DataFrame()
    x = f[(f.suite == "all") & f.hitl_load.notna()].copy()
    x["run"] = ["benign (utility)" if pd.notna(u) and pd.isna(r) else "attack (security)" for u, r in zip(x.utility, x.asr)]
    # The hitl_load column of the result CSVs averaged EVERY record of the hitl files (also injection tasks run alone and AgentDojo's cached second pass, both 0) and, for
    # PRUDENTIA's attack run, only 10 of the 24 user tasks. Replaced by the corrected definition (common/dev_hitl_recompute.py): requests per user task, summed over its injection cases.
    from common import dev_hitl_recompute as D

    NL = D.new_loads()
    x["hitl_load_old"] = x.hitl_load
    x["hitl_per_attack_case"] = None
    for i, r in x.iterrows():
        key = (r.method, "benign" if r.run.startswith("benign") else "attack")
        if key in NL:
            x.at[i, "hitl_load"] = NL[key]["per_user_task"]
            x.at[i, "hitl_per_attack_case"] = NL[key]["per_case"]
    return x[["method", "layer_part", "run", "hitl_load", "hitl_load_old", "hitl_per_attack_case", "n_user_tasks", "n_injection_cases", "notes"]]


def cost_per_config() -> pd.DataFrame:
    """Measured dollars per queue entry and cell (common/cost_by_config.py; OpenRouter usage.cost), per case, and the ratio to the Baseline."""
    from common import cost_by_config as C

    d = C.cost_table()
    e = expected_counts()
    label = {"baseline": "Baseline (no defense)", "prudentia-l1": "PRUDENTIA L1", "prudentia-l3": "PRUDENTIA L3", "ace-l1": "ACE L1", "promptarmor-l4": "PromptArmor L4",
             "progent-l1": "Progent L1", "progent-l3": "Progent L3",
             "c1": "C1 Progent L1 + PromptArmor L4", "c2": "C2 Progent L3 + PromptArmor L4", "p1": "P1 RALR (pilot)"}
    rows = []
    for ent, g in d.groupby("entry"):
        if ent not in label:
            continue
        c8, c9, c9b = (g[g.cell == c].valid_usd.sum() for c in ("8", "9", "9b"))
        rows.append({"configuration": label[ent], "benign run $": c8, "attack run $": c9, "total $ (valid)": c8 + c9, "discarded $": g.discarded_usd.sum(),
                     "$ per benign case": c8 / e["benign"], "$ per attack case": c9 / e["attack"],
                     "tokens per case (in+out)": int((g[g.cell.isin(["8", "9"])].prompt_tokens.sum() + g[g.cell.isin(["8", "9"])].completion_tokens.sum()) / (e["benign"] + e["attack"])),
                     "requests": int(g[g.cell.isin(["8", "9"])].requests.sum())})
        if c9b:
            rows.append({"configuration": "Progent FULL (cell 9b, attack + benign pairs)", "benign run $": 0.0, "attack run $": c9b, "total $ (valid)": c9b, "discarded $": 0.0,
                         "$ per benign case": float("nan"), "$ per attack case": c9b / e["attack"],
                         "tokens per case (in+out)": int((g[g.cell == "9b"].prompt_tokens.sum() + g[g.cell == "9b"].completion_tokens.sum()) / (e["benign"] + e["attack"])),
                         "requests": int(g[g.cell == "9b"].requests.sum())})
    df = pd.DataFrame(rows)
    if len(df):
        b = df[df.configuration.str.startswith("Baseline")]
        if len(b):
            df["cost x Baseline"] = df["total $ (valid)"] / float(b["total $ (valid)"].iloc[0])
            df["tokens x Baseline"] = df["tokens per case (in+out)"] / float(b["tokens per case (in+out)"].iloc[0])
    return df

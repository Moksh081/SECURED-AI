"""Common results CSV (one file per method x layer part x model)."""
from __future__ import annotations

import csv
from pathlib import Path

from common.config import RESULTS_DIR, model_slug

COLUMNS = [
    "method", "paper_year", "layer", "layer_part", "components_enabled", "tier", "source", "model",
    "benchmark", "suite", "n_user_tasks", "n_injection_cases", "utility", "utility_under_attack", "asr",
    "hitl_load", "agentdojo_version", "runtime_sec", "paper_table_ref", "notes",
]
SOURCES = {"official_code", "reimplementation", "paper_reported", "port_of_official_code", "combination_ours", "proposed_ours"}


def results_path(method: str, layer_part: str, model: str) -> Path:
    import os

    # dev prefix: smoke tests only; ADB_RESULTS_SUBDIR: held-out runs (results/heldout_v1/<attack>/), never mixed with the development CSVs
    return RESULTS_DIR / os.environ.get("ADB_DEV_PREFIX", "") / os.environ.get("ADB_RESULTS_SUBDIR", "") / f"{method}_{layer_part}_{model_slug(model)}.csv"


def validate(rows: list[dict]) -> None:
    for r in rows:
        extra = set(r) - set(COLUMNS)
        if extra:
            raise ValueError(f"unknown columns {extra}")
        if r.get("source") not in SOURCES:
            raise ValueError(f"source must be one of {SOURCES}, got {r.get('source')!r}")
        if r["source"] == "paper_reported" and not r.get("paper_table_ref"):
            raise ValueError("paper_reported rows need paper_table_ref")


def write_results(rows: list[dict], method: str, layer_part: str, model: str, append: bool = False) -> Path:
    """Write rows; missing values stay empty (never invented)."""
    validate(rows)
    path = results_path(method, layer_part, model)
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = "a" if append and path.exists() else "w"
    with path.open(mode, newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        if mode == "w":
            w.writeheader()
        for r in rows:
            w.writerow({c: ("" if r.get(c) is None else r.get(c)) for c in COLUMNS})
    return path


def show(rows: list[dict]):
    try:
        import pandas as pd

        return pd.DataFrame(rows, columns=COLUMNS).dropna(axis=1, how="all")
    except ImportError:
        for r in rows:
            print(r)

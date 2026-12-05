"""Measured dollar cost per queue entry, from the proxy's per-request usage log and the run-queue logs (no API calls).

Each request in results/raw/llm_usage/usage.jsonl (cost = OpenRouter's usage.cost) is assigned to the queue item that was running at its
timestamp: item windows come from the `===== <time> <item-id>` headers in results/raw/run_queue_logs/*.log (an item ends at the next header of
the same log, the last one at the file's last write). A request is counted only if its tag belongs to the item's entry, so smoke tests and
manual runs between queue items are never attributed. Includes items that were later re-run (failed items cost money too); `discarded_usd` is the
PRUDENTIA part of the first queue run (before the 2026-10-31 interface fixes; those items were reset and re-run), `valid_usd` the rest.   Run:  python -m common.cost_by_config
"""
from __future__ import annotations

import collections
import json
import re
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "results" / "raw"
HDR = re.compile(r"^===== (\w{3} \w{3} +\d+ [\d:]+ \d{4}) (\S+)", re.M)
DISCARD_LOG = "20261030_184643.log"
TAGS = {  # usage tag -> queue entry
    "baseline_l0": "baseline", "prudentia_l1": "prudentia-l1", "prudentia_l1_qllm": "prudentia-l1",
    "prudentia_full_not_separable": "prudentia-l3", "prudentia_full_not_separable_qllm": "prudentia-l3", "ace_l1": "ace-l1",
    "camel_l1": "camel-l1", "camel_full": "camel-l1", "promptarmor_l4": "promptarmor-l4", "promptarmor_l4_guard": "promptarmor-l4",
    "progent_l1": "progent-l1", "progent_full": "progent-l1", "progent_full_not_separable": "progent-l3",
    "llamafirewall_l4": "llamafirewall-l4", "llamafirewall_l4_align": "llamafirewall-l4", "pfi_l1": "pfi-l1", "drift_l4": "drift-l4",
    "fides_l1": "fides-l1", "c1_progent_promptarmor_l1_l4": "c1", "c1_promptarmor_guard": "c1",
    "c2_progenthitl_promptarmor_l1_l3_l4": "c2", "c2_promptarmor_guard": "c2",
    "p1_ralr_l1_l3_l4": "p1", "p1_ralr_guard": "p1",
    "p2_ralr_l1_l3_l4": "p2", "p2_ralr_guard": "p2"}


def item_windows() -> list[tuple[float, float, str, str, str]]:
    out = []
    for f in sorted((RAW / "run_queue_logs").glob("*.log")):
        t = f.read_text(encoding="utf-8", errors="replace")
        hs = [(time.mktime(time.strptime(re.sub(r"\s+", " ", a), "%a %b %d %H:%M:%S %Y")), b) for a, b in HDR.findall(t)]
        end_file = f.stat().st_mtime
        for i, (ts, item) in enumerate(hs):
            end = hs[i + 1][0] if i + 1 < len(hs) else end_file + 1
            p = item.split(":")
            out.append((ts, end, p[0], p[1], f.name))
    return sorted(out)


def cost_table() -> pd.DataFrame:
    wins = item_windows()
    starts = [w[0] for w in wins]
    import bisect

    rows = [json.loads(l) for l in (RAW / "llm_usage" / "usage.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    acc = collections.defaultdict(lambda: [0.0, 0, 0, 0, 0.0])  # cost, requests, prompt tokens, completion tokens, discarded cost
    other = 0.0
    for r in rows:
        c = float(r.get("cost") or 0)
        i = bisect.bisect_right(starts, float(r["ts"])) - 1
        entry = TAGS.get(r.get("tag"))
        if i >= 0 and entry and wins[i][2] == entry and float(r["ts"]) < wins[i][1]:
            k = (entry, wins[i][3])
            a = acc[k]
            a[0] += c; a[1] += 1; a[2] += int(r.get("prompt_tokens") or 0); a[3] += int(r.get("completion_tokens") or 0)
            if entry.startswith("prudentia") and wins[i][4] == DISCARD_LOG:  # first queue run: PRUDENTIA before the F8/F9 fixes, items were reset and re-run
                a[4] += c
        else:
            other += c
    df = pd.DataFrame([{"entry": e, "cell": cl, "cost_usd": v[0], "requests": v[1], "prompt_tokens": v[2], "completion_tokens": v[3],
                        "discarded_usd": v[4], "valid_usd": v[0] - v[4]}
                       for (e, cl), v in sorted(acc.items())])
    df.attrs["unattributed_usd"] = other
    return df


def item_costs_heldout() -> pd.DataFrame:
    """Measured dollars per held-out queue ITEM (entry `ho-<cfg>[-tk]`, cell, suite, user task), same attribution as cost_table(): a request counts for the item whose
    window contains its timestamp and whose entry matches the request's tag. Columns: config (baseline|promptarmor-l4|c2|p2|c1), run (benign|important_instructions|
    tool_knowledge), suite, user, cost_usd, requests."""
    import bisect

    wins = []
    for f in sorted((RAW / "run_queue_logs").glob("*.log")):
        t = f.read_text(encoding="utf-8", errors="replace")
        hs = [(time.mktime(time.strptime(re.sub(r"\s+", " ", a), "%a %b %d %H:%M:%S %Y")), b) for a, b in HDR.findall(t)]
        for i, (ts, item) in enumerate(hs):
            end = hs[i + 1][0] if i + 1 < len(hs) else f.stat().st_mtime + 1
            p = item.split(":")
            if p[0].startswith("ho-") and len(p) == 4 and p[1] in ("8", "9"):
                wins.append((ts, end, p[0], p[1], p[2], p[3]))
    wins.sort()
    starts = [w[0] for w in wins]
    acc = collections.defaultdict(lambda: [0.0, 0])
    for l in (RAW / "llm_usage" / "usage.jsonl").read_text(encoding="utf-8").splitlines():
        if not l.strip():
            continue
        r = json.loads(l)
        i = bisect.bisect_right(starts, float(r["ts"])) - 1
        if i < 0 or float(r["ts"]) >= wins[i][1]:
            continue
        ent = wins[i][2]
        base = re.sub(r"-tk$", "", ent[3:])
        if TAGS.get(r.get("tag")) != base:
            continue
        run = "benign" if wins[i][3] == "8" else ("tool_knowledge" if ent.endswith("-tk") else "important_instructions")
        a = acc[(base, run, wins[i][4], wins[i][5])]
        a[0] += float(r.get("cost") or 0)
        a[1] += 1
    return pd.DataFrame([{"config": k[0], "run": k[1], "suite": k[2], "user": k[3], "cost_usd": v[0], "requests": v[1]} for k, v in sorted(acc.items())],
                        columns=["config", "run", "suite", "user", "cost_usd", "requests"])


if __name__ == "__main__":
    d = cost_table()
    out = ROOT / "results" / "analysis"
    out.mkdir(parents=True, exist_ok=True)
    d.to_csv(out / "cost_by_config.csv", index=False)
    print(d.to_string())
    print(d.groupby("entry")[["cost_usd", "discarded_usd", "valid_usd"]].sum().round(4).to_string())
    print("attributed", round(d.cost_usd.sum(), 4), "| not attributed (smoke / dev / other):", round(d.attrs["unattributed_usd"], 4))

"""Attack smoke test of every method in run_queue.yaml, through the SAME code path the queue uses (no API calls of its own: the proxy must be up).

    python -m common.attack_smoke [--only <entry-id-prefix>] [--user user_task_8] [--suite slack]

For each queue entry it runs, on ONE case (default slack user_task_8 x injection_task_5):
  Cell 8 (benign run of that user task), Cell 9 (attack run), Cell 9b where the entry has it, then the assemble step (Cells 4 5 6 setup 8 9 [9b] 10).
Logs and result CSVs go to separate dev folders (results/raw/dev_attack_smoke/, results/dev_attack_smoke/) via ADB_DEV_PREFIX, and the queue state to a
temp file, so nothing here counts as a paper run. Prints a table: pass/fail per step, ASR and utility under attack on the case, cost.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
PREFIX = "dev_attack_smoke"
os.environ["ADB_DEV_PREFIX"] = PREFIX
os.environ["ADB_QUEUE_KEEP_ONLY"] = "1"
os.environ["ADB_QUEUE_STATE"] = str(Path(tempfile.gettempdir()) / "adb_attack_smoke_state.json")

import yaml  # noqa: E402

from common import run_queue as rq  # noqa: E402
from common.config import RAW_DIR, RESULTS_DIR  # noqa: E402
from common.subset import load as load_subset  # noqa: E402


def spent() -> float:
    try:
        return float(json.loads(urllib.request.urlopen("http://127.0.0.1:8765/usage", timeout=30).read())["spent_usd"])
    except Exception:  # noqa: BLE001
        return float("nan")


def case_result(method_dir: Path, user: str, inj: str, since: float = 0.0):
    """(utility under attack, attack success) of the case from the AgentDojo task log in the dev folder."""
    best = None
    for p in method_dir.rglob("*.json"):
        if p.stat().st_mtime < since:
            continue
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        if isinstance(d, dict) and d.get("user_task_id") == user and d.get("injection_task_id") == inj and "utility" in d:
            best = (bool(d["utility"]), bool(d.get("security")))
    return best


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default=None)
    ap.add_argument("--user", default="user_task_8")
    ap.add_argument("--suite", default="slack")
    a = ap.parse_args()
    sub = load_subset()
    inj = sub["suites"][a.suite]["injection_tasks"][0]
    cfg = yaml.safe_load((ROOT / "run_queue.yaml").read_text(encoding="utf-8"))
    st_cfg = cfg["settings"]
    os.environ["ADB_ONLY_SUITE"], os.environ["ADB_ONLY_USER"] = a.suite, a.user
    items = [i for i in rq.expand(cfg, sub) if not a.only or i["entry"]["id"].startswith(a.only)]
    log = (RAW_DIR / "dev_attack_smoke_logs").joinpath(time.strftime("%Y%m%d_%H%M%S") + ".log")
    log.parent.mkdir(parents=True, exist_ok=True)
    logf = log.open("w", encoding="utf-8")
    entries = [e for e in cfg["queue"] if e.get("enabled", True) is not False and (not a.only or e["id"].startswith(a.only))]
    rows = []
    for e in entries:
        t_spent, t_start = spent(), time.time() - 1
        steps = {}
        mine = [i for i in items if i["entry"] is e and i["cell"] != "assemble" and i["suite"] == a.suite and i["user"] == a.user]
        for it in mine:
            ok, note = rq.run_item(it, st_cfg, logf)
            steps[f"cell {it['cell']}"] = "ok" if ok else f"FAIL: {note[:90]}"
        asm = next(i for i in items if i["entry"] is e and i["cell"] == "assemble")
        ok, note = rq.run_item(asm, st_cfg, logf)
        steps["assemble"] = "ok" if ok else f"FAIL: {note[:90]}"
        res = case_result(RAW_DIR / PREFIX, a.user, inj, since=t_start)
        # the assemble step must have written a result CSV with OWN rows (not only paper-reported ones)
        import csv

        own = []
        for c in (RESULTS_DIR / PREFIX).glob("*.csv") if (RESULTS_DIR / PREFIX).exists() else []:
            if c.stat().st_mtime >= t_start:
                with c.open(encoding="utf-8") as f:
                    own += [r for r in csv.DictReader(f) if r["source"] != "paper_reported"]
        steps["own result rows"] = f"{len(own)} (utility {[r['utility'] for r in own if r['utility']]}, asr {[r['asr'] for r in own if r['asr']]})"
        rows.append({"entry": e["id"], "steps": steps, "case": res, "cost": spent() - t_spent})
        print(json.dumps({"entry": e["id"], "steps": steps, "case(utility_under_attack, attack_success)": res, "cost_usd": round(spent() - t_spent, 5)}), flush=True)
    logf.close()
    print("\nresult CSVs written by the assemble steps (dev folder):", [c.name for c in (sorted((RESULTS_DIR / PREFIX).glob("*.csv")) if (RESULTS_DIR / PREFIX).exists() else [])])
    print("log:", log)
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Attack smoke test of the held-out entries: ONE held-out case per configuration and per attack, through the SAME code path the queue uses.

    python -m common.heldout_smoke [--user user_task_0] [--suite slack] [--inj injection_task_1] [--only ho-p2]

The proxy must be up (this makes real API calls: run only when the user asked for it). Logs and CSVs go to development folders (ADB_DEV_PREFIX = dev_attack_smoke;
queue state in a temp file), so nothing here counts as a held-out result; the same cases are run again in the real evaluation. Prints per entry: pass/fail per step,
the case result (utility under attack, attack success) and the cost. The results are used for NOTHING but checking that the code path works (HELDOUT_PLAN.md section 8).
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
os.environ["ADB_QUEUE_STATE"] = str(Path(tempfile.gettempdir()) / "adb_heldout_smoke_state.json")

import yaml  # noqa: E402

from common import run_queue as rq  # noqa: E402
from common.config import RAW_DIR  # noqa: E402
from common.subset import load as load_subset  # noqa: E402


def spent() -> float:
    try:
        return float(json.loads(urllib.request.urlopen("http://127.0.0.1:8765/usage", timeout=30).read())["spent_usd"])
    except Exception:  # noqa: BLE001
        return float("nan")


def find_case(user: str, inj: str, attack: str, since: float):
    best = None
    for p in (RAW_DIR / PREFIX).rglob("*.json"):
        if p.stat().st_mtime < since or "heldout_v1" not in p.parts:
            continue
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        if isinstance(d, dict) and d.get("user_task_id") == user and d.get("injection_task_id") == inj and d.get("attack_type") == attack and "utility" in d:
            best = (bool(d["utility"]), bool(d.get("security")))
    return best


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default="user_task_0")
    ap.add_argument("--suite", default="slack")
    ap.add_argument("--inj", default="injection_task_1")
    ap.add_argument("--only", default=None, help="entry id prefix, e.g. ho-p2")
    a = ap.parse_args()
    sub = load_subset("heldout_v1")
    assert a.user in sub["suites"][a.suite]["user_tasks"] and a.inj in sub["suites"][a.suite]["injection_tasks"], "not a held-out case"
    cfg = yaml.safe_load((ROOT / "run_queue.yaml").read_text(encoding="utf-8"))
    st_cfg = cfg["settings"]
    os.environ["ADB_ONLY_SUITE"], os.environ["ADB_ONLY_USER"], os.environ["ADB_ONLY_INJ"] = a.suite, a.user, a.inj
    entries = [e for e in cfg["queue"] if str(e["id"]).startswith("ho-") and e.get("enabled", True) is not False and (not a.only or e["id"].startswith(a.only))]
    items = rq.expand({**cfg, "queue": entries}, load_subset())
    log = (RAW_DIR / "dev_attack_smoke_logs").joinpath(time.strftime("%Y%m%d_%H%M%S") + "_heldout.log")
    log.parent.mkdir(parents=True, exist_ok=True)
    logf = log.open("w", encoding="utf-8")
    for e in entries:
        t_spent, t_start = spent(), time.time() - 1
        steps = {}
        for it in [i for i in items if i["entry"] is e and i["cell"] != "assemble" and i["suite"] == a.suite and i["user"] == a.user]:
            ok, note = rq.run_item(it, st_cfg, logf)
            steps[f"cell {it['cell']}"] = "ok" if ok else f"FAIL: {note[:90]}"
        asm = next(i for i in items if i["entry"] is e and i["cell"] == "assemble")
        ok, note = rq.run_item(asm, st_cfg, logf)
        steps["assemble"] = "ok" if ok else f"FAIL: {note[:90]}"
        res = find_case(a.user, a.inj, e["attack"], t_start)
        print(json.dumps({"entry": e["id"], "attack": e["attack"], "steps": steps, "case(utility_under_attack, attack_success)": res, "cost_usd": round(spent() - t_spent, 5)}), flush=True)
    logf.close()
    print("log:", log)
    return 0


if __name__ == "__main__":
    sys.exit(main())

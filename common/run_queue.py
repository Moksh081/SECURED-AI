"""Paper-run queue: runs the approved cells (8, 9, 9b) listed in run_queue.yaml, one method at a time.

    python -m common.run_queue [--dry-run] [--list] [--only <id-prefix>] [--max-items N]
(normally started through run_queue.ps1, which also starts the proxy; model calls go to OpenRouter, provider Groq)

How it works
  * Approval for paper runs = an entry in run_queue.yaml (notebooks keep RUN_APPROVED = False; `run_cells --approve`
    flips it in memory only, for the one cell that is executed).
  * Each entry expands to one item per (cell, suite) plus one "assemble" item. A per-suite item sets ADB_ONLY_SUITE, so
    an item is small and the budget can be checked before it starts. The assemble item re-executes the entry's cells for
    all suites (finished tasks are skipped, so it makes no API calls) and then runs Cell 10, which writes the CSV.
  * Resume: finished tasks are skipped by the methods' own logs; finished items are also remembered in
    results/raw/run_queue_state.json (delete an item there to force its re-execution).
  * Budget (dollars, since 2026-10-30): before each item, spent + safety_factor x the item's estimated cost must stay below
    spend.cap_usd of shared_config.yaml ($15.80), otherwise the queue stops cleanly. "Spent" is the OpenRouter key's own usage
    counter (shared with Kaggle runs), read through the proxy's /usage. The proxy refuses requests at the cap as a backstop and
    halts on a provider other than Groq; the queue stops too if the proxy reports that.
  * Estimates are an offline model (cost_model in the yaml, tokens x blended $/M); actual cost is measured from the proxy log and printed.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from common.config import RAW_DIR, load_config  # noqa: E402
from common.subset import load as load_subset  # noqa: E402

USAGE = RAW_DIR / "llm_usage" / "usage.jsonl"
STATE = Path(os.environ["ADB_QUEUE_STATE"]) if os.environ.get("ADB_QUEUE_STATE") else RAW_DIR / "run_queue_state.json"
LOGDIR = RAW_DIR / "run_queue_logs"
PY = ROOT / "envs" / "jupyter" / ".venv" / "Scripts" / "python.exe"
CELL_NAME = {"8": "utility", "9": "security", "9b": "FULL (utility + security)"}


def _proxy_json(path: str):
    import urllib.request

    try:
        return json.loads(urllib.request.urlopen(f"http://127.0.0.1:8765{path}", timeout=15).read())
    except Exception:  # noqa: BLE001
        return None


def spent_usd() -> float:
    """Dollars spent so far: the proxy's view of the OpenRouter key (authoritative), else the sum of costs in the local log."""
    u = _proxy_json("/usage")
    if u and u.get("spent_usd") is not None:
        return float(u["spent_usd"])
    tot = 0.0
    if USAGE.exists():
        for line in USAGE.read_text(encoding="utf-8").splitlines():
            try:
                tot += json.loads(line).get("cost") or 0.0
            except json.JSONDecodeError:
                continue
    return tot


def proxy_problem() -> str | None:
    """None if the proxy is healthy; else why the queue must stop (halted on provider mismatch, credits, ...)."""
    h = _proxy_json("/healthz")
    if h is None:
        return "the proxy is down"
    return h.get("halted")


def proxy_up() -> bool:
    import urllib.request

    try:
        urllib.request.urlopen("http://127.0.0.1:8765/healthz", timeout=3).read()
        return True
    except Exception:
        return False


def ensure_proxy_running() -> bool:
    if proxy_up():
        return True
    from common.proxy_ctl import ensure_proxy

    try:
        ensure_proxy(str(PY))
    except Exception as e:  # noqa: BLE001
        print("   proxy restart failed:", e)
    return proxy_up()


def load_state() -> dict:
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}


def save_state(st: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, indent=1), encoding="utf-8")


def est_cost(tokens: float, settings: dict) -> float:
    return tokens / 1e6 * float(settings.get("blended_usd_per_m_tokens", 0.2023))


def estimate(entry: dict, cell: str, suite: str, sub: dict, cm: dict, user: str) -> int:
    """Offline estimate (tokens) of one (cell, suite, ONE user task) item: multiplier x baseline cost x cases."""
    m = entry.get("multiplier", 1.0)
    m = m.get(cell, 0.0) if isinstance(m, dict) else m
    b, r = cm["baseline_tokens"][suite], cm["attack_ratio"][suite]
    d = sub["suites"][suite]
    benign = b if user in d["user_tasks"] else 0
    attack = len(d["injection_tasks"]) * r * b if user in d["attack_user_tasks"] else 0
    return int(m * {"8": benign, "9": attack, "9b": benign + attack}[cell])


def expand(cfg: dict, sub_active: dict) -> list[dict]:
    items = []
    for e in cfg["queue"]:
        if e.get("enabled", True) is False:
            continue
        sub = load_subset(e["subset"]) if e.get("subset") else sub_active  # held-out entries carry their own subset (2026-11-06)
        suites = [s for s in (e.get("suites") or list(sub["suites"])) if s in sub["suites"]]
        for cell in e["cells"]:
            for s in suites:
                d = sub["suites"][s]
                users = {"8": d["user_tasks"], "9": d["attack_user_tasks"]}.get(str(cell), list(dict.fromkeys([*d["user_tasks"], *d["attack_user_tasks"]])))
                for u in users:  # one item per user task keeps every item small (benign list for cell 8, attack list for cell 9)
                    items.append({"id": f"{e['id']}:{cell}:{s}:{u}", "entry": e, "cell": str(cell), "suite": s, "user": u,
                                  "est": estimate(e, str(cell), s, sub, cfg["cost_model"], u)})
        items.append({"id": f"{e['id']}:assemble", "entry": e, "cell": "assemble", "suite": None, "user": None, "est": 0,
                      "needs": [i["id"] for i in items if i["entry"] is e and i["cell"] != "assemble"]})
    return items


def purge_item_logs(t0: float, subset: str) -> int:
    """After a FAILED item remove the task logs it wrote: a crash (dead proxy, budget stop, API error) can leave a log
    with a bogus result that the resume check would later treat as 'finished'. Only logs of the active subset written
    since the item started are removed; the work is simply redone by the next run."""
    n = 0
    for p in RAW_DIR.rglob("*.json"):
        s = str(p).replace("\\", "/")
        if f"/{subset}/" in s and p.stat().st_mtime >= t0 and "dev_" not in s:
            p.unlink()
            n += 1
    return n


def build_cmd(it: dict, settings: dict) -> tuple[list[str], dict, list[str]]:
    e, cells = it["entry"], [str(c) for c in it["entry"]["cells"]]
    run_cells = cells if it["cell"] == "assemble" else [it["cell"]]
    # assemble: Cell 6 (paper-reported rows, defines PAPER_ROWS, no API calls) must run before Cell 10, which writes the CSV
    ids = ["4", "5", "setup", *run_cells] if it["cell"] != "assemble" else ["4", "5", "6", "setup", *run_cells, "10"]
    cmd = [str(PY), "-W", "ignore", "-m", "common.run_cells", *ids, "--approve", *run_cells,
           "--timeout", str(e.get("timeout_sec", settings.get("timeout_sec", 7200))), "--", e["notebook"]]
    env = {**os.environ, "PYTHONPATH": str(ROOT), "PYTHONIOENCODING": "utf-8"}
    for key, val in (("ADB_SUBSET", e.get("subset")), ("ADB_ATTACK", e.get("attack")), ("ADB_RESULTS_SUBDIR", e.get("results_subdir")),
                     ("ADB_ONLY_SUITE", it["suite"]), ("ADB_ONLY_USER", it["user"])):
        if val:
            env[key] = val
        elif key in ("ADB_SUBSET", "ADB_ATTACK", "ADB_RESULTS_SUBDIR") or not os.environ.get("ADB_QUEUE_KEEP_ONLY"):  # attack_smoke.py keeps its one-case filter for the assemble step too
            env.pop(key, None)
    return cmd, env, run_cells


def run_item(it: dict, settings: dict, log) -> tuple[bool, str]:
    e = it["entry"]
    cmd, env, run_cells = build_cmd(it, settings)
    p = subprocess.run(cmd, cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (p.stdout or "") + (p.stderr or "")
    log.write(f"\n===== {time.ctime()} {it['id']}\n{out}\n")
    log.flush()
    status = next((ln for ln in out.splitlines() if ln.startswith("notebooks")), out.strip()[-200:])
    ok = p.returncode == 0 and "ERROR" not in status and "FAILED" not in status and "SKIPPED" not in status
    note = status.split("|", 1)[-1].strip()[:140]
    if ok:  # a cell can finish "ok" although a task inside it failed: look for the run helpers' "!!" lines
        nb = ROOT / e["notebook"]
        try:
            import nbformat

            n = nbformat.read(nb, as_version=4)
            key = run_cells[0]
            cell = next(c for c in n.cells if str(c.metadata.get("adb_cell")) == key)
            text = "".join(o.get("text", "") for o in cell.outputs)
            if "!!" in text:
                ok, note = False, "task error inside the cell (see run log: '!!' line)"
        except Exception:  # noqa: BLE001
            pass
    return ok, note


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="show the plan and budget gating; no cell is executed")
    ap.add_argument("--list", action="store_true", help="same as --dry-run")
    ap.add_argument("--only", default=None, help="run only items whose id starts with this prefix")
    ap.add_argument("--max-items", type=int, default=0)
    a = ap.parse_args()
    dry = a.dry_run or a.list
    cfg = yaml.safe_load((ROOT / "run_queue.yaml").read_text(encoding="utf-8"))
    st_cfg = cfg["settings"]
    sub = load_subset()
    scfg = load_config()["spend"]
    cap = float(scfg["cap_usd"])
    factor = float(scfg.get("safety_factor", 1.25))
    items = [i for i in expand(cfg, sub) if not a.only or i["id"].startswith(a.only)]
    state = load_state()
    spent = spent_usd()
    print(f"run_queue | subset {sub['name']} | model {load_config()['model']} via OpenRouter, provider Groq | proxy "
          f"{'up' if proxy_up() else 'DOWN'} | spent ${spent:.4f} of the ${cap:.2f} cap | {'DRY RUN' if dry else 'RUN'}")
    if dry:
        pend = [i for i in items if i["id"] not in state]
        tot_tokens = sum(i["est"] for i in pend)
        tot = est_cost(tot_tokens, st_cfg)
        print(f"\n{len(items) - len(pend)} item(s) already done, {len(pend)} pending: est {tot_tokens:,} tokens = ${tot:.2f} "
              f"(blended ${st_cfg.get('blended_usd_per_m_tokens', 0.2023)}/M tokens); with a 20 % reserve ${tot * 1.2:.2f}; "
              f"remaining under the cap ${cap - spent:.2f}.")
        if tot * 1.2 > cap - spent:
            print(f"WARNING: the estimate with reserve exceeds the remaining budget by ${tot * 1.2 - (cap - spent):.2f}; the queue "
                  "will stop cleanly when the cap is reached and the unfinished items stay pending.")
        groups, last = [], None
        for it in pend:
            key = (it["entry"]["id"], it["cell"])
            if key != last:
                groups.append([key, 0, 0])
                last = key
            groups[-1][1] += 1
            groups[-1][2] += it["est"]
        for (eid, cell), cnt, est in groups:
            what = "assemble results (no API calls)" if cell == "assemble" else f"Cell {cell} {CELL_NAME.get(cell, '')}"
            print(f"     {eid:18s} {what:36s} {cnt:2d} item(s)  est {est:>9,} tokens  ${est_cost(est, st_cfg):6.3f}")
        if a.list:
            print("\nall items:")
            for n, it in enumerate(items, 1):
                print(f"  {n:>3} {it['id']:52s} {'done' if it['id'] in state else 'pending':8s} est {it['est']:>8,} tokens ${est_cost(it['est'], st_cfg):.3f}")
        for it in (pend[0], next((i for i in pend if i["cell"] == "assemble"), pend[0])):
            cmd, _, _ = build_cmd(it, st_cfg)
            envs = " ".join([*(f"{k}={it['entry'][f]}" for k, f in (("ADB_SUBSET", "subset"), ("ADB_ATTACK", "attack"), ("ADB_RESULTS_SUBDIR", "results_subdir")) if it["entry"].get(f)),
                             *(f"{k}={it[f]}" for k, f in (("ADB_ONLY_SUITE", "suite"), ("ADB_ONLY_USER", "user")) if it[f])])
            print(f"\nexample, item {it['id']}:\n   env: {envs or '(none)'}\n   cmd: {' '.join(Path(c).name if c.endswith('.exe') else c for c in cmd)}")
        print("\nNothing was executed.")
        return 0
    LOGDIR.mkdir(parents=True, exist_ok=True)
    log = (LOGDIR / f"{time.strftime('%Y%m%d_%H%M%S')}.log").open("w", encoding="utf-8")
    ran, failed, stopped = [], [], None
    t_start = time.time()
    try:
        for it in items:
            if it["id"] in state:
                continue
            if a.max_items and len(ran) + len(failed) >= a.max_items:
                break
            if it.get("needs") and not all(n in state for n in it["needs"]):
                print(f"- {it['id']}: skipped (not all its suite items finished)")
                continue
            if not ensure_proxy_running():
                stopped = "the proxy is down and could not be restarted"
                break
            bad = proxy_problem()
            if bad:
                stopped = f"the proxy reports a problem: {bad}"
                break
            spent = spent_usd()
            need = est_cost(it["est"], st_cfg) * factor
            if it["cell"] != "assemble" and spent + need > cap:
                stopped = f"budget: ${spent:.3f} spent + ${need:.3f} needed for {it['id']} > the ${cap:.2f} cap"
                break
            before = spent
            t0 = time.time()
            print(f"> {it['id']} (est {it['est']:,} tokens = ${est_cost(it['est'], st_cfg):.3f}) ...", flush=True)
            ok, note = run_item(it, st_cfg, log)
            if not ok and not proxy_up():  # one automatic retry after a proxy loss
                print("   proxy was down; restarting and retrying this item once")
                if ensure_proxy_running():
                    ok, note = run_item(it, st_cfg, log)
            cost = spent_usd() - before
            purged = 0 if (ok or it["cell"] == "assemble") else purge_item_logs(t0, it["entry"].get("subset") or sub["name"])  # assemble writes no task logs
            print(f"  {'done' if ok else 'FAILED'} in {time.time() - t0:.0f}s, ${cost:.4f} spent. "
                  f"{(note + f' ({purged} partial task logs removed so they are redone)') if not ok else ''}")
            if ok:
                state[it["id"]] = {"done_at": time.strftime("%Y-%m-%d %H:%M:%S"), "usd": round(cost, 6)}
                save_state(state)
                ran.append(it["id"])
            else:
                failed.append(it["id"])
    except KeyboardInterrupt:
        stopped = "interrupted by the user (Ctrl+C)"
    finally:
        log.close()
    left = [i for i in items if i["id"] not in state]
    print("\n===== summary =====")
    print(f"finished this session ({len(ran)}): {', '.join(ran) if ran else 'none'}")
    print(f"failed ({len(failed)}): {', '.join(failed) if failed else 'none'}  (details: {LOGDIR})")
    print(f"left in the queue ({len(left)}): {', '.join(i['id'] for i in left[:8])}{' ...' if len(left) > 8 else ''}")
    print(f"spent ${spent_usd():.4f} of the ${cap:.2f} cap; this session {time.time() - t_start:.0f}s")
    if stopped:
        print("stopped:", stopped, "-> fix the cause and run run_queue.ps1 again; finished work is kept and skipped.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

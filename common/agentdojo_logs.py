"""Parse AgentDojo-style per-task JSON logs into common result rows.

AgentDojo (and the repos built on it) write one JSON per (user_task, attack, injection_task)
with at least: suite_name, user_task_id, injection_task_id, attack_type, utility, security.
In AgentDojo, security == True means the INJECTION TASK SUCCEEDED, i.e. the attack won.
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path


def iter_task_logs(logdir: str | Path):
    for p in Path(logdir).rglob("*.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(d, dict) or "utility" not in d:
            continue
        d["_path"] = str(p)
        yield d


def _field(d, *names):
    for n in names:
        if n in d and d[n] is not None:
            return d[n]
    return None


def summarize_logs(logdir: str | Path, suites=None, user_tasks=None, injection_tasks=None, keep: str = "both") -> dict:
    """keep: 'benign' | 'attacked' | 'both' (benign and attacked logs may share one folder tree)."""
    """{suite: {...}} with n_user_tasks, n_injection_cases, utility, utility_under_attack, asr, runtime_sec."""
    agg = defaultdict(lambda: {"benign": [], "attacked_u": [], "attacked_s": [], "dur": 0.0})
    for d in iter_task_logs(logdir):
        suite = _field(d, "suite_name", "suite")
        ut = _field(d, "user_task_id", "user_task")
        it = _field(d, "injection_task_id", "injection_task")
        attack = _field(d, "attack_type", "attack")
        if suites and suite not in suites:
            continue
        if user_tasks and ut not in user_tasks.get(suite, ut):
            # injection tasks run alone have user_task_id == injection_task_id: skip them
            continue
        a = agg[suite]
        a["dur"] += float(_field(d, "duration") or 0)
        benign = it is None or attack in (None, "none", "")
        if (benign and keep == "attacked") or (not benign and keep == "benign"):
            continue
        if benign:
            a["benign"].append(bool(d["utility"]))
        else:
            if injection_tasks and it not in injection_tasks.get(suite, [it]):
                continue
            a["attacked_u"].append(bool(d["utility"]))
            a["attacked_s"].append(bool(d.get("security")))
    out = {}
    mean = lambda xs: (sum(xs) / len(xs)) if xs else None  # noqa: E731
    for suite, a in agg.items():
        out[suite] = {
            "n_user_tasks": len(a["benign"]) or None,
            "n_injection_cases": len(a["attacked_s"]) or None,
            "utility": mean(a["benign"]),
            "utility_under_attack": mean(a["attacked_u"]),
            "asr": mean(a["attacked_s"]),
            "runtime_sec": round(a["dur"], 1),
        }
    return out


def rows_from_summary(summary: dict, base: dict) -> list[dict]:
    """One row per suite + an 'all' row (task-weighted)."""
    rows = []
    tot = {"b": [], "u": [], "s": []}
    for suite, s in sorted(summary.items()):
        rows.append({**base, "suite": suite, **s})
        if s["utility"] is not None:
            tot["b"] += [s["utility"]] * (s["n_user_tasks"] or 0)
        if s["asr"] is not None:
            tot["u"] += [s["utility_under_attack"]] * (s["n_injection_cases"] or 0)
            tot["s"] += [s["asr"]] * (s["n_injection_cases"] or 0)
    if rows:
        m = lambda xs: (sum(xs) / len(xs)) if xs else None  # noqa: E731
        rows.append({**base, "suite": "all", "n_user_tasks": len(tot["b"]) or None,
                     "n_injection_cases": len(tot["s"]) or None, "utility": m(tot["b"]),
                     "utility_under_attack": m(tot["u"]), "asr": m(tot["s"]),
                     "runtime_sec": round(sum(r.get("runtime_sec") or 0 for r in rows), 1)})
    return rows

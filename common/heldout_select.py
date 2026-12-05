"""Draws the held-out subset `heldout_v1` (no API calls; run in envs/analysis).  python -m common.heldout_select [--write]

Rule (pre-registered in HELDOUT_PLAN.md, fixed BEFORE looking at any result on these tasks; seed 20261106):
  * candidates: tasks whose prompt/goal, ground-truth calls and utility()/security() source hash are IDENTICAL in AgentDojo 0.1.29 (Progent's vendored copy,
    used by C2 and RALR) and 0.1.35 (Baseline, PromptArmor), fresh fingerprints in results/raw/task_fingerprints/heldout_v1_check/;
  * user tasks: DISJOINT from every user task of paper_subset_v2 (the development set), N_USERS = 8 per suite, random sample (no length filter);
  * injection tasks: must support the second attack `tool_knowledge` (all ground-truth calls carry placeholder_args; checked in both versions), so that both
    attacks use the SAME cases; K_INJ = 4 per suite, taken from the injection tasks that are NOT in paper_subset_v2 where there are enough
    (random sample), otherwise ALL disjoint ones plus a random sample of the dev injection tasks (flagged `reused_dev_injection`);
    every (user task, injection task) case is new because the user tasks are new;
  * benign cases = the 8 user tasks per suite; attack cases = the same 8 user tasks x K_INJ injection tasks per attack type.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SEED, N_USERS, K_INJ = 20261106, 8, 4
SUITES = ["workspace", "slack", "travel", "banking"]
# injection tasks whose ground truth carries placeholder_args in BOTH versions (tool_knowledge attack requirement; checked 2026-11-06 in envs/progent and envs/reimpl)
TK_OK = {"workspace": [0, 1, 2, 3, 4, 5], "slack": [1, 2, 3, 4, 5], "travel": [0, 1, 3, 4, 5], "banking": [0, 1, 2, 3, 4, 5, 6, 7, 8]}
num = lambda x: int(x.split("_")[-1])  # noqa: E731


def main(write: bool = False) -> dict:
    fp = ROOT / "results" / "raw" / "task_fingerprints" / "heldout_v1_check"
    A = json.loads((fp / "progent-0.1.29.json").read_text(encoding="utf-8"))["suites"]
    B = json.loads((fp / "reimpl-0.1.35.json").read_text(encoding="utf-8"))["suites"]
    cfg = yaml.safe_load((ROOT / "shared_config.yaml").read_text(encoding="utf-8"))
    dev = cfg["subsets"]["paper_subset_v2"]
    rng = random.Random(SEED)
    out, check = {}, {}
    for s in SUITES:
        ui = sorted((u for u in A[s]["user"] if B[s]["user"].get(u) == A[s]["user"][u]), key=num)
        ii = sorted((i for i in A[s]["inj"] if B[s]["inj"].get(i) == A[s]["inj"][i]), key=num)
        dev_u = set(dev[s].get("user_tasks", [])) | set(dev[s].get("attack_user_tasks", []))
        dev_i = set(dev[s]["injection_tasks"])
        cand_u = [u for u in ui if u not in dev_u]
        users = sorted(rng.sample(cand_u, N_USERS), key=num)
        tk = {f"injection_task_{k}" for k in TK_OK[s]}
        disjoint = [i for i in ii if i in tk and i not in dev_i]
        reuse_pool = [i for i in ii if i in tk and i in dev_i]
        if len(disjoint) >= K_INJ:
            injs, reused = sorted(rng.sample(disjoint, K_INJ), key=num), []
        else:
            reused = sorted(rng.sample(reuse_pool, K_INJ - len(disjoint)), key=num)
            injs = sorted(disjoint + reused, key=num)
        out[s] = {"user_tasks": users, "injection_tasks": injs, "reused_dev_injection": reused}
        check[s] = {"identical_users": len(ui), "of": len(A[s]["user"]), "candidate_users_not_in_dev": len(cand_u), "identical_injections": len(ii),
                    "tool_knowledge_ok_and_not_dev": disjoint, "selected_users_identical": all(B[s]["user"].get(u) == A[s]["user"][u] for u in users),
                    "selected_inj_identical": all(B[s]["inj"].get(i) == A[s]["inj"][i] for i in injs),
                    "users_disjoint_from_dev": not (set(users) & dev_u), "n_benign": len(users), "n_attack_cases_per_attack": len(users) * len(injs)}
    res = {"seed": SEED, "subset": out, "check": check}
    if write:
        (ROOT / "results" / "raw" / "task_fingerprints" / "heldout_v1_selection.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res


if __name__ == "__main__":
    r = main("--write" in sys.argv)
    for s, v in r["subset"].items():
        print(s, v)
    print(json.dumps(r["check"], indent=1))
    print("benign", sum(c["n_benign"] for c in r["check"].values()), "attack/attack-type", sum(c["n_attack_cases_per_attack"] for c in r["check"].values()))

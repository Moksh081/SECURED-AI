"""Task subsets. The ACTIVE subset is read from shared_config.yaml (`subset:` + `subsets:`),
so a larger subset (e.g. paper_subset) can be added by editing the config only.

`python -m common.subset propose` re-draws a candidate subset from the offline estimates
(seed from config; prints YAML to paste into the config, changes nothing by itself).
Selection rule of the proposal: per suite, K_INJ injection tasks and K_USER user tasks sampled
with random.Random(seed) among tasks whose estimated undefended peak request is <= the cap
(with and without the injection). Bias: the longest tasks are excluded; same for all methods.
"""
from __future__ import annotations

import json
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common.config import RAW_DIR, load_config  # noqa: E402

K_USER, K_INJ, PEAK_CAP = 1, 1, {"default": 5500, "travel": 6500}


def load(name: str | None = None) -> dict:
    """Normalised active subset: {name, benchmark_version, attack, smoke_suite, suites:{s:{user_tasks, injection_tasks}}}.
    `all` expands to every task of the suite (needs agentdojo; resolved lazily by runner)."""
    cfg = load_config()
    name = name or cfg["subset"]
    raw = (cfg.get("subsets") or {}).get(name)
    if raw is None:
        raise KeyError(f"subset {name!r} is not defined under `subsets:` in shared_config.yaml")
    # attack_user_tasks (optional): user tasks used in the attack runs when they differ from the benign ones (paper_subset_v2)
    suites = {s: {"user_tasks": raw[s].get("user_tasks", "all"), "injection_tasks": raw[s].get("injection_tasks", "all"),
                  "attack_user_tasks": raw[s].get("attack_user_tasks") or raw[s].get("user_tasks", "all")}
              for s in cfg["suites"] if s in raw}
    missing = [s for s in cfg["suites"] if s not in raw]
    if missing:
        raise KeyError(f"subset {name!r} has no entry for suites {missing}")
    # ADB_SMOKE_SUITE overrides only the smoke suite for one process tree (measurements); the saved config is untouched
    smoke = os.environ.get("ADB_SMOKE_SUITE") or raw.get("smoke_suite", cfg["suites"][0])
    return {"name": name, "purpose": raw.get("purpose", ""), "benchmark_version": cfg.get("benchmark_version", "v1.2"),
            "attack": cfg["attack"], "smoke_suite": smoke, "suites": suites,
            "not_comparable": raw.get("not_comparable") or {}}  # {method: [suite, ...]}


def propose(k_user=K_USER, k_inj=K_INJ, peak_cap=PEAK_CAP) -> dict:
    cfg = load_config()
    version = cfg.get("benchmark_version", "v1.2")
    rng = random.Random(cfg.get("seed", 0))
    num = lambda x: int(x.split("_")[-1])  # noqa: E731
    out = {}
    for s in cfg["suites"]:
        c = json.loads((RAW_DIR / "estimates" / f"{s}_{version}.json").read_text(encoding="utf-8"))
        cap = peak_cap.get(s, peak_cap["default"]) if isinstance(peak_cap, dict) else peak_cap

        def users_ok(injs):
            return sorted((u for u, v in c["user"].items() if v["peak"] <= cap
                           and all(c["pairs"][f"{u}|{i}"]["peak"] <= cap for i in injs)), key=num)

        inj_ok = sorted((i for i, v in c["injection_alone"].items()
                         if v["peak"] <= cap and len(users_ok([i])) >= k_user), key=num)
        injs = sorted(rng.sample(inj_ok, k_inj), key=num)
        users = sorted(rng.sample(users_ok(injs), k_user), key=num)
        out[s] = {"user_tasks": users, "injection_tasks": injs}
    return out


if __name__ == "__main__":
    if sys.argv[1:2] == ["propose"]:
        k = int(sys.argv[2]) if len(sys.argv) > 2 else K_USER
        for s, d in propose(k_user=k).items():
            print(f"    {s}: {{user_tasks: {d['user_tasks']}, injection_tasks: {d['injection_tasks']}}}")
    else:
        print(json.dumps(load(), indent=1))

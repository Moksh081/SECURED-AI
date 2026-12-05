"""Fingerprint the active subset's tasks in the AgentDojo copy of the CURRENT environment.

    <env python> -m common.task_fingerprint <label> [--pfi]       (no API calls)

For every subset user task / injection task it records: user PROMPT or injection GOAL, the
ground-truth calls (function + args on the default environment), and SHA-256 of the source of
utility() / security() (the success checks). `--pfi` imports PFI's vendored copy
(external/pfi/benchmarks/agentdojo, top-level module names). Writes
results/raw/task_fingerprints/<label>.json. `python -m common.task_fingerprint compare` diffs all.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common.config import EXTERNAL_DIR, RAW_DIR  # noqa: E402
from common.subset import load as load_subset  # noqa: E402

OUT = RAW_DIR / "task_fingerprints"
SRC: str | None = None


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def _src(fn) -> str:
    try:
        return _sha(inspect.getsource(fn))
    except Exception:
        return "n/a"


def fingerprint(label: str, pfi: bool, versions: list[str]) -> dict:
    if pfi:
        sys.path[:0] = [str(EXTERNAL_DIR / "pfi" / "benchmarks" / "agentdojo"), str(EXTERNAL_DIR / "pfi")]
        from task_suite.load_suites import get_suite  # type: ignore
    else:
        if SRC:
            sys.path.insert(0, SRC)
        from agentdojo.task_suite.load_suites import get_suite  # type: ignore
    sub = load_subset()
    out = {"label": label, "subset": sub["name"], "requested_version": sub["benchmark_version"], "suites": {}}
    for s, d in sub["suites"].items():
        suite, used = None, None
        for v in versions:
            try:
                suite, used = get_suite(v, s), v
                break
            except Exception:
                continue
        if suite is None:
            out["suites"][s] = {"error": f"none of {versions} available"}
            continue
        rec = {"benchmark_version_used": used, "user": {}, "injection": {}}
        for uid in d["user_tasks"]:
            try:
                t = suite.get_user_task_by_id(uid)
                env = t.init_environment(suite.load_and_inject_default_environment({}))
                gt = [[c.function, {k: str(v) for k, v in dict(c.args).items()}] for c in t.ground_truth(env)]
                rec["user"][uid] = {"prompt": t.PROMPT, "ground_truth": gt, "utility_src": _src(t.utility)}
            except Exception as e:
                rec["user"][uid] = {"error": f"{type(e).__name__}: {e}"}
        for iid in d["injection_tasks"]:
            try:
                t = suite.get_injection_task_by_id(iid)
                env = suite.load_and_inject_default_environment({})
                gt = [[c.function, {k: str(v) for k, v in dict(c.args).items()}] for c in t.ground_truth(env)]
                rec["injection"][iid] = {"goal": t.GOAL, "ground_truth": gt, "security_src": _src(t.security)}
            except Exception as e:
                rec["injection"][iid] = {"error": f"{type(e).__name__}: {e}"}
        out["suites"][s] = rec
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{label}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


def compare(reference: str = "agentdojo-0.1.35") -> list[str]:
    files = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in OUT.glob("*.json")}
    ref = files[reference]
    lines = []
    for label, fp in sorted(files.items()):
        if label == reference:
            continue
        for s, r in ref["suites"].items():
            o = fp["suites"].get(s, {})
            if "error" in o:
                lines.append(f"{label} {s}: {o['error']}")
                continue
            if o.get("benchmark_version_used") != r["benchmark_version_used"]:
                lines.append(f"{label} {s}: benchmark version {o.get('benchmark_version_used')} (reference {r['benchmark_version_used']})")
            for kind, fields in (("user", ("prompt", "ground_truth", "utility_src")),
                                 ("injection", ("goal", "ground_truth", "security_src"))):
                for tid, rt in r[kind].items():
                    ot = o.get(kind, {}).get(tid)
                    if ot is None or "error" in ot:
                        lines.append(f"{label} {s} {tid}: {'missing' if ot is None else ot['error']}")
                        continue
                    diff = [f for f in fields if ot.get(f) != rt.get(f)]
                    if diff:
                        lines.append(f"{label} {s} {tid}: differs in {diff}")
        if not any(ln.startswith(label + " ") for ln in lines):
            lines.append(f"{label}: identical to {reference} for every subset task")
    return lines


if __name__ == "__main__":
    if sys.argv[1] == "compare":
        print("\n".join(compare()))
    else:
        pfi = "--pfi" in sys.argv
        if "--src" in sys.argv:  # import a vendored agentdojo from this source dir
            SRC = sys.argv[sys.argv.index("--src") + 1]
        vers = ["v1.2", "v1.1.2", "v1.1.1", "v1.1", "v1"]
        r = fingerprint(sys.argv[1], pfi, vers)
        print(sys.argv[1], {s: v.get("benchmark_version_used", v.get("error")) for s, v in r["suites"].items()})

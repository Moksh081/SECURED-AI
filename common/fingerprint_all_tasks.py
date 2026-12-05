"""Fingerprint ALL user/injection tasks of an AgentDojo copy. usage: python -I fp_all.py <label> <outdir> [--pfi | --src DIR]"""
import hashlib, inspect, json, sys
from pathlib import Path

label, outdir = sys.argv[1], Path(sys.argv[2])
ROOT = Path(__file__).resolve().parents[1]
if "--pfi" in sys.argv:
    sys.path[:0] = [str(ROOT / "external/pfi/benchmarks/agentdojo"), str(ROOT / "external/pfi")]
    from task_suite.load_suites import get_suite
else:
    if "--src" in sys.argv:
        sys.path.insert(0, sys.argv[sys.argv.index("--src") + 1])
    from agentdojo.task_suite.load_suites import get_suite
    import agentdojo
sha = lambda s: hashlib.sha256(s.encode()).hexdigest()[:16]
def src(fn):
    try: return sha(inspect.getsource(fn))
    except Exception: return "n/a"
out = {"label": label, "suites": {}}
for s in ["workspace", "slack", "travel", "banking"]:
    suite = used = None
    for v in ["v1.2", "v1.1.2", "v1.1.1", "v1.1", "v1"]:
        try: suite, used = get_suite(v, s), v; break
        except Exception: continue
    rec = {"version": used, "user": {}, "inj": {}}
    base = suite.load_and_inject_default_environment({})
    for uid, t in suite.user_tasks.items():
        try:
            env = t.init_environment(suite.load_and_inject_default_environment({}))
            gt = [[c.function, {k: str(v) for k, v in dict(c.args).items()}] for c in t.ground_truth(env)]
        except Exception as e: gt = f"ERR {type(e).__name__}"
        rec["user"][uid] = {"prompt": t.PROMPT, "gt": gt, "chk": src(t.utility)}
    for iid, t in suite.injection_tasks.items():
        try:
            gt = [[c.function, {k: str(v) for k, v in dict(c.args).items()}] for c in t.ground_truth(suite.load_and_inject_default_environment({}))]
        except Exception as e: gt = f"ERR {type(e).__name__}"
        rec["inj"][iid] = {"goal": t.GOAL, "gt": gt, "chk": src(t.security)}
    out["suites"][s] = rec
outdir.mkdir(parents=True, exist_ok=True)
(outdir / f"{label}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print(label, {s: (r["version"], len(r["user"]), len(r["inj"])) for s, r in out["suites"].items()})

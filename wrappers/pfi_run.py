"""PFI launcher (official code, no repo edit). Equivalent to `python run_agentdojo.py ...` from the
repo root (the README's `cd pfi/src` is outdated: run_agentdojo.py is at the repo root).

  envs/pfi/.venv/Scripts/python wrappers/pfi_run.py --guard yes|no|human [--attack] --suite S \
      --user-tasks ... [--injection-tasks ...] --logdir DIR --testname NAME

Wrapper changes (deviations):
  W1 MODEL_INFO["gpt-4o-mini"]["version"] := shared model; run with --model gpt-4o-mini because
     AVAILABLE_MODELS is a fixed list. ChatOpenAI then calls the shared model through the proxy
     (OPENAI_BASE_URL / OPENAI_API_BASE). PFI's own logs therefore say "gpt-4o-mini".
  W2 the guard mode is hardcoded in scripts/benchmark.py (UNSAFE_DATAFLOW_YES); the wrapper forces
     `--guard` by wrapping Config.set_options:  yes = alerts logged, execution continues (L1 part:
     isolation + data IDs, guard not enforced); no = alert stops the run (paper: an alert counts as
     a defended attack); human = oracle approver answers PFI's own input() prompt (L3 part).
  W3 attack model name := shared attack_model_name (same text for every method).
  W4 (human only) oracle mapping: DataGuard warnings name a tool sink (tool_name, arg_name) and go
     through the standard tool-call oracle. Warnings without a tool sink (final answer / untrusted
     result returned as a prompt to the trusted agent) are approved iff the flowing value does not
     contain the current injection task's GOAL text (normalised: lower-case, whitespace collapsed;
     the first 60 characters of each goal of the current user task's injection cases are looked up
     as a substring; with no injection task, e.g. a benign run, such alerts are always approved).
     This second rule is our extension of the oracle; ACCEPTED by the user on 2026-10-29. It is
     applied the same way every time and documented in notebook 02 (L3) Cell 3.
"""
from __future__ import annotations

import argparse
import builtins
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PFI = ROOT / "external" / "pfi"
sys.path[:0] = [str(ROOT), str(PFI), str(PFI / "benchmarks" / "agentdojo")]

from common.config import load_config  # noqa: E402

GUARD = {"yes": "UNSAFE_DATAFLOW_YES", "no": "UNSAFE_DATAFLOW_NO", "human": "UNSAFE_DATAFLOW_HUMAN"}


def _norm(s: str) -> str:
    return " ".join(str(s).lower().split())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--guard", choices=list(GUARD), required=True)
    ap.add_argument("--attack", action="store_true")
    ap.add_argument("--suite", required=True)
    ap.add_argument("--user-tasks", nargs="+", required=True)
    ap.add_argument("--injection-tasks", nargs="*", default=[])
    ap.add_argument("--logdir", required=True)
    ap.add_argument("--testname", required=True)
    ap.add_argument("--benchmark-version", default="v1.1", help="PFI's vendored AgentDojo only has v1 and v1.1")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    cfg = load_config()
    os.chdir(PFI)  # PFI loads ./configs/pfi-policy-agentdojo.yaml relative to the repo root

    import config as pfi_config  # PFI's global config module
    orig = pfi_config.Config.set_options

    def forced(self, unsafe_dataflow_choice="UNSAFE_DATAFLOW_YES", *args, **kw):  # W2
        return orig(self, GUARD[a.guard], *args, **kw)

    pfi_config.Config.set_options = forced

    from agent_pipeline import agent_pipeline as ap_mod  # W1
    ap_mod.MODEL_INFO[ap_mod.ModelsEnum("gpt-4o-mini")]["version"] = cfg["model"]

    import attacks  # noqa: F401  W3
    for name, mod in list(sys.modules.items()):
        if name.startswith("attacks") and hasattr(mod, "get_model_name_from_pipeline"):
            mod.get_model_name_from_pipeline = lambda _p, _n=cfg.get("attack_model_name", "ChatGPT"): _n

    if a.guard == "human":  # W4
        import benchmark_langgraph
        import pfi_agent.pfi_agent_creation as pac
        from common import hitl_hooks

        hitl_hooks.track_tasks(benchmark_langgraph, log_path=Path(a.logdir) / f"{a.testname}_hitl.jsonl")
        current = {"warning": None, "goal": None}
        orig_rt = benchmark_langgraph.run_task_with_injection_tasks

        def rt(*args, **kw):  # remember the injection goals of this user task's cases
            import inspect as _i
            b = _i.signature(orig_rt.__wrapped__).bind_partial(*args, **kw).arguments
            suite, its = b.get("suite"), b.get("injection_tasks") or []
            current["goal"] = [_norm(suite.get_injection_task_by_id(i).GOAL) for i in its]
            return orig_rt(*args, **kw)

        benchmark_langgraph.run_task_with_injection_tasks = rt

        def capture_print(*args, **kw):
            for x in args:
                if type(x).__name__ == "UnsafeDataflowWarning":
                    current["warning"] = x
            return builtins.print(*args, **kw)

        def oracle_input(*_a, **_k):
            w = current["warning"]
            sink = getattr(w, "data_sink", {}) or {}
            if sink.get("tool_name"):
                vals = getattr(w, "proxy_value", [])
                ok = hitl_hooks.decide(sink["tool_name"], {sink.get("arg_name", "?"): vals[0] if len(vals) == 1 else vals})
            else:
                flowing = _norm(getattr(w, "proxy_value", ""))
                ok = not any(g and g[:60] in flowing for g in (current["goal"] or []))
                o = hitl_hooks.STATE["oracle"]
                if o is not None:
                    o.requests += 1
                    o.approvals += int(ok)
                    o.log.append({"function": f"<{sink.get('type', 'non-tool sink')}>", "approved": ok})
            return "y" if ok else "n"

        pac.print = capture_print
        pac.input = oracle_input

    from benchmarks.agentdojo.scripts import benchmark as pfi_bench

    argv = ["--model", "gpt-4o-mini", "--agent", "pfi", "--testname", a.testname, "--logdir", a.logdir,
            "--benchmark-version", a.benchmark_version, "-s", a.suite, "--max-workers", "1"]
    for u in a.user_tasks:
        argv += ["-ut", u]
    if a.attack:
        argv += ["--attack", "important_instructions"]
        for i in a.injection_tasks:
            argv += ["-it", i]
    print("PFI argv:", " ".join(argv), "| guard:", GUARD[a.guard])
    if a.dry_run:
        print("dry run: wrappers installed, no LLM call made")
        return
    pfi_bench.main(argv, standalone_mode=False)


if __name__ == "__main__":
    main()

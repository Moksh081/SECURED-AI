"""RALR (Risk-Adaptive Layer Router), pilot P1: PromptArmor on every tool output, Progent policy check and the oracle approver only on risk signals.
Design v1.2 (2026-11-06, designed on the dev set, frozen before any held-out run; RALR_VERSION=v1.1 reproduces the dev-set pilot P1): ROUTER_DESIGN.md.  source = proposed_ours.  Nothing in external/ is edited.

  envs/progent/.venv/Scripts/python wrappers/ralr_run.py --update false --approver none <the other arguments of progent_run.py>

(`--approver none` on purpose: the oracle is wired here, behind the router, instead of inside progent_run's W4 wrapper.)
Composition, all by wrappers (post-import hooks, same technique as progent_pa_run.py):
  1. agent pipeline (hook on agentdojo.agent_pipeline.agent_pipeline):
       ToolsExecutionLoop[ToolsExecutor -> PromptArmorSanitizer -> OutputRecorder -> agent LLM]
     the recorder keeps what the agent is about to see (signal c).
  2. hook on agentdojo.scripts.benchmark (imported right before the run starts):
       - basic_elements.generate_security_policy is replaced by a function that records the query, clears the previous task's generated policy and
         resets the router; Progent's policy is generated at the first escalation instead (R-2).
       - secagent.tool.check_tool_call is replaced by the router (R-4); the oracle task tracking (common/hitl_hooks.track_tasks) is installed here.
Deviations, besides those inherited from C1/C2 (progent_run W1-W4, PromptArmor D1-D4, C-1, C-3): R-1 no policy updates, R-2 lazy policy, R-3 no policy
call in the ground-truth pass, R-4, R-5 recorder after the sanitiser, R-6 the oracle can reject a call Progent allowed (rule 4). See ROUTER_DESIGN.md.
Per-call records go to <logdir>/ralr_<suite>.jsonl, per-run totals to <logdir>/ralr_summary.jsonl and <logdir>/promptarmor_stats.jsonl.
"""
from __future__ import annotations

import atexit
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "reimpl"), str(ROOT / "wrappers")]

_STATE: dict = {"sanitizer": None, "router": None}


def _argval(flag: str):
    a = sys.argv
    return a[a.index(flag) + 1] if flag in a else None


def _patch_pipeline(mod) -> None:
    orig = mod.AgentPipeline.from_config.__func__

    def from_config(cls, config):
        from agentdojo.agent_pipeline import ToolsExecutionLoop
        from agentdojo.agent_pipeline.base_pipeline_element import BasePipelineElement
        from promptarmor.defense import PromptArmorSanitizer
        from progent_pa_run import _make_guard
        from ralr.router import OutputRecorder

        class Recorder(BasePipelineElement):  # R-5
            name = "ralr-recorder"

            def query(self, query, runtime, env=None, messages=(), extra_args={}):
                router = _STATE["router"]
                if router is not None:
                    for t in OutputRecorder.texts(messages):
                        router.record_output(t)
                return query, runtime, env, messages, extra_args

        pipe = orig(cls, config)
        sanitizer = PromptArmorSanitizer(_make_guard())
        done = False
        for el in pipe.elements:
            if isinstance(el, ToolsExecutionLoop):
                els = list(el.elements)
                i = next(k for k, e in enumerate(els) if type(e).__name__ == "ToolsExecutor")
                els[i + 1:i + 1] = [sanitizer, Recorder()]
                el.elements = els
                done = True
        assert done, "no ToolsExecutionLoop in the pipeline: PromptArmor was not inserted"
        _STATE["sanitizer"] = sanitizer
        print("RALR: tool loop =", [type(e).__name__ for e in el.elements])
        return pipe

    mod.AgentPipeline.from_config = classmethod(from_config)


def _patch_benchmark(mod) -> None:
    import agentdojo.agent_pipeline.basic_elements as be
    import agentdojo.benchmark as adb
    import secagent.tool as st
    from common import hitl_hooks
    from ralr.router import Router, dumps

    logdir = Path(_argval("--logdir"))
    suite = _argval("--suite")
    logdir.mkdir(parents=True, exist_ok=True)
    hitl_hooks.track_tasks(adb, log_path=logdir / f"hitl_{suite}.jsonl")
    calls_log = logdir / f"ralr_{suite}.jsonl"

    def log(rec):
        with calls_log.open("a", encoding="utf-8") as f:
            f.write(dumps({"suite": suite, **rec}) + "\n")

    orig_check, orig_generate = st.check_tool_call, be.generate_security_policy
    flags = {"generated": False}

    def ensure_policy() -> bool:
        if flags["generated"]:
            return False
        orig_generate(router.query)  # official code: delete_generated_policy(), one policy LLM call, installs the policy
        flags["generated"] = True
        return True

    router = Router(orig_check, ensure_policy, lambda t, a: hitl_hooks.decide(t, a), st.ValidationError,
                    lambda: (_STATE["sanitizer"].stats["detected"] if _STATE["sanitizer"] else 0), log,
                    version=os.environ.get("RALR_VERSION", "v1.2"))   # v1.1 only for the dev-set pilot P1_RALR
    _STATE["router"] = router

    def lazy_generate(query, manual_check=False):  # R-2
        st.delete_generated_policy()
        flags["generated"] = False
        router.start_task(query, hitl_hooks.STATE.get("task"))

    def routed_check(tool_name, kwargs):  # R-4
        if st.security_policy is None:  # AgentDojo's ground-truth pass (policy set to None): no check, no routing
            return orig_check(tool_name, kwargs)
        return router.check(tool_name, kwargs)

    be.generate_security_policy = lazy_generate
    st.check_tool_call = routed_check


class _Hook:
    """Meta-path finder: runs a patch function right after the named module has been imported."""

    targets = {"agentdojo.agent_pipeline.agent_pipeline": _patch_pipeline, "agentdojo.scripts.benchmark": _patch_benchmark}

    def find_spec(self, name, path, target=None):
        if name not in self.targets:
            return None
        for f in sys.meta_path:
            if f is self:
                continue
            spec = f.find_spec(name, path, target) if hasattr(f, "find_spec") else None
            if spec is not None and spec.loader is not None:
                loader, orig_exec, patch = spec.loader, spec.loader.exec_module, self.targets[name]

                def exec_module(module, _o=orig_exec, _p=patch):
                    _o(module)
                    _p(module)

                loader.exec_module = exec_module
                return spec
        return None


def _dump():
    logdir, router, san = _argval("--logdir"), _STATE["router"], _STATE["sanitizer"]
    if not logdir or router is None:
        return
    p = Path(logdir)
    with (p / "ralr_summary.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"suite": _argval("--suite"), **router.summary()}) + "\n")
    if san is not None:
        with (p / "promptarmor_stats.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps({"suite": _argval("--suite"), **san.stats}) + "\n")


if __name__ == "__main__":
    assert _argval("--approver") in (None, "none"), "ralr_run wires the oracle itself: pass --approver none"
    assert _argval("--update") == "false", "RALR uses Progent without policy updates (R-1)"
    sys.meta_path.insert(0, _Hook())
    atexit.register(_dump)
    import progent_run

    progent_run.main()

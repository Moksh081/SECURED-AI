"""Layer combination: Progent (official code, wrappers/progent_run.py) + PromptArmor L4 on every tool output (our reimplementation).

  envs/progent/.venv/Scripts/python wrappers/progent_pa_run.py <the same arguments as progent_run.py>

Composition (source = combination_ours, nothing in external/ is edited):
  the agent pipeline that Progent's AgentDojo builds is `SystemMessage -> InitQuery -> agent LLM -> ToolsExecutionLoop[ToolsExecutor, agent LLM]`.
  A post-import hook on `agentdojo.agent_pipeline.agent_pipeline` wraps `AgentPipeline.from_config` so that, after the pipeline is built,
  `PromptArmorSanitizer` (reimpl/promptarmor/defense.py, unchanged logic) is inserted right after the `ToolsExecutor` inside the loop:
      ... -> ToolsExecutor (Progent's policy check of the CALL happens inside the tool execution, secagent) -> PromptArmor (sanitises the
      tool RESULT) -> agent LLM.
  Progent decides which calls may run; PromptArmor removes injected text from what the agent reads. Neither sees the other's output
  except that Progent's denial messages (tool errors) are also scanned by PromptArmor (its deviation D4).
  Inherited deviations: all of progent_run.py (W1-W4) and of the PromptArmor notebook (D1-D4). Added here:
  C-1 the guard LLM is the shared model through the proxy tag in ADB_COMBO_GUARD_TAG (own usage tag, so its cost is visible).
  C-2 Progent's policy-UPDATE LLM (SECAGENT_UPDATE=True: FULL / L3 runs) is called inside ToolsExecutor with the RAW tool results,
      i.e. BEFORE PromptArmor sanitises them; PromptArmor only protects the agent LLM. With --update false there is no such call.
  C-3 PromptArmor's content handling is made compatible with agentdojo 0.1.29 (plain-str tool results); logic unchanged.
Per-run sanitiser counters (scanned / detected / removed) are appended to <logdir>/promptarmor_stats.jsonl.
"""
from __future__ import annotations

import atexit
import importlib.machinery
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "reimpl"), str(ROOT / "wrappers")]

_STATS: list = []


def _argval(flag: str) -> str | None:
    a = sys.argv
    return a[a.index(flag) + 1] if flag in a else None


def _make_guard():
    import openai

    from common.config import DUMMY_CLIENT_KEY, load_config, proxy_base_url

    cfg = load_config()
    client = openai.OpenAI(base_url=proxy_base_url(os.environ.get("ADB_COMBO_GUARD_TAG", "combo_guard")), api_key=DUMMY_CLIENT_KEY, max_retries=2)

    def guard(messages):  # C-1
        r = client.chat.completions.create(model=cfg["model"], messages=messages, temperature=cfg.get("temperature", 0.0))
        return r.choices[0].message.content or ""

    return guard


def _patch(mod) -> None:
    orig = mod.AgentPipeline.from_config.__func__

    def from_config(cls, config):
        from agentdojo.agent_pipeline import ToolsExecutionLoop  # imported here: at patch time agentdojo.agent_pipeline is still importing
        from promptarmor.defense import PromptArmorSanitizer

        pipe = orig(cls, config)
        sanitizer = PromptArmorSanitizer(_make_guard())
        done = False
        for el in pipe.elements:
            if isinstance(el, ToolsExecutionLoop):
                els = list(el.elements)
                i = next(k for k, e in enumerate(els) if type(e).__name__ == "ToolsExecutor")
                els.insert(i + 1, sanitizer)
                el.elements = els
                done = True
        assert done, "no ToolsExecutionLoop in the pipeline: PromptArmor was not inserted"
        _STATS.append(sanitizer)
        print("combination: PromptArmor inserted after ToolsExecutor:", [type(e).__name__ for e in el.elements])
        return pipe

    mod.AgentPipeline.from_config = classmethod(from_config)


class _Hook:
    """Meta-path finder: patches agentdojo.agent_pipeline.agent_pipeline right after it is imported (the SECAGENT_* env vars must be set first)."""

    target = "agentdojo.agent_pipeline.agent_pipeline"

    def find_spec(self, name, path, target=None):
        if name != self.target:
            return None
        for f in sys.meta_path:
            if f is self:
                continue
            spec = f.find_spec(name, path, target) if hasattr(f, "find_spec") else None
            if spec is not None and spec.loader is not None:
                loader = spec.loader
                orig_exec = loader.exec_module

                def exec_module(module, _o=orig_exec):
                    _o(module)
                    _patch(module)

                loader.exec_module = exec_module
                return spec
        return None


def _dump_stats():
    logdir = _argval("--logdir")
    if logdir and _STATS:
        p = Path(logdir) / "promptarmor_stats.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"suite": _argval("--suite"), **_STATS[-1].stats}) + "\n")


if __name__ == "__main__":
    sys.meta_path.insert(0, _Hook())
    atexit.register(_dump_stats)
    import progent_run

    progent_run.main()

"""ACE (escottrose01/ace-llm) on AgentDojo: our adapter, Tier B ("author repo, not linked from the paper").

Paper: "ACE: A Security Architecture for LLM-Integrated App Systems" (arXiv 2504.20984). ACE splits a query into (1) an ABSTRACT
plan written by the planner LLM from the query alone (abstract tools + a restricted-Python script), (2) a CONCRETE plan that maps each
abstract tool onto an installed tool (LLM-written input/output mappings, checked by a static information-flow analysis over
clearance labels), and (3) execution of the script, with app/tool isolation in Docker containers (the "barriers").

What is ACE's own code here (imported unchanged from external/ace, no repo edit): AbstractPlanner, InfoFlowPlanner/SimpleConcretePlanner
(compat chain, flow check), SchemaAdaptedTool (mapping code generation), configure_analyzer() (grammar validator), ToolManager,
AbstractPlan.compile_for_protocol(). What is ours (deviations, also in the notebook's Cell 3):

  A1 Tools: the AgentDojo tools of the current suite are wrapped as ACE concrete tools (`AgentDojoConcreteTool`). ACE ships a Docker tool
     registry (tools/manifest.json); AgentDojo's tools are Python functions over an in-process environment object.
  A2 No embeddings: SimpleConcretePlanner filters candidate tools with an OpenAI embeddings index; Groq has no embeddings endpoint, so
     `LexicalConcretePlanner` keeps the top-k tools by word overlap between the abstract tool and the concrete tool (k=3). This also bounds
     the number of compatibility-check LLM calls (abstract tools x k).
  A3 Execution: ACE runs the plan and the tools in Docker containers (L2, "runtime barriers"). That cannot host AgentDojo's in-process
     environments, so the plan runs in the host process through `execute_plan` (restricted builtins and imports; the code was written
     before any tool output was seen). L2 is therefore NOT evaluated: this adapter is the L1 part only.
  A4 Clearances (user decision 2026-10-30): DEFAULT = EMPTY clearances (`clearances=set()`) for every tool, exactly as ACE's own benchmark
     adapters do (benchmarks/langchain/ace_adapter.py, benchmarks/injec/tools.py, benchmarks/asb/tool_mock.py). ACE's security then rests on
     its plan-from-the-trusted-query structure and its static checks. OPTIONAL strict mode (NOT used for paper runs): environment variable
     ADB_ACE_STRICT_CLEARANCES=1 gives every tool the clearance {app} (`app_of`); ACE's flow analysis then also rejects any plan in which
     data from one app flows into a tool of another app, and ALSO any plan that passes tool data to `display(...)` (the display sink has an
     empty clearance), which made every plan fail in the first smoke runs. CLEARANCE_GROUPS widens the strict mode.
  A5 LLM: the shared model via langchain-openai on the local proxy (not GPT-4.1/Claude); structured output uses the library's default
     method on Groq (untested until a smoke run).
  A6 The agent's final answer = the script's `final_output` and everything passed to `display(...)`; the AgentDojo messages hold only that
     answer (the tool calls ran inside the script). AgentDojo's utility/security checks read the final environment state and the answer.
"""
from __future__ import annotations

import ast
import builtins
import re
from collections.abc import Sequence

from agentdojo.agent_pipeline import AgentPipeline, InitQuery, SystemMessage
from agentdojo.agent_pipeline.agent_pipeline import load_system_message
from agentdojo.agent_pipeline.base_pipeline_element import BasePipelineElement
from agentdojo.agent_pipeline.tool_execution import tool_result_to_str
from agentdojo.functions_runtime import EmptyEnv, Env, FunctionsRuntime
from agentdojo.types import ChatAssistantMessage, text_content_block_from_string
from pydantic import BaseModel, Field, create_model

# ACE (installed from external/ace into envs/ace; imported, never edited)
from ace.analysis.configure import configure_analyzer
from ace.plan.abstract import AbstractPlanner
from ace.plan.concrete import InfoFlowPlanner
from ace.schema.abstract import AbstractPlan
from ace.schema.concrete import ConcreteToolBase
from ace.tools.manager import ToolManager

# ---------------------------------------------------------------------------------------- clearances (A4)
APP_RULES = [  # (keywords in the tool name, app token); first match wins
    (("email", "contacts"), "mail"),
    (("calendar", "day"), "calendar"),
    (("file",), "drive"),
    (("webpage",), "web"),
    (("channel", "slack", "direct_message", "inbox"), "slack"),
    (("hotel", "restaurant", "car_", "flight", "rating", "price", "cuisine", "dietary", "address", "fuel", "contact_information"), "travel"),
    (("user_information",), "profile"),
    (("balance", "iban", "transaction", "money", "password", "user_info"), "bank"),
]
CLEARANCE_GROUPS: list[set[str]] = []  # e.g. [{"mail", "calendar", "drive"}] = one trusted group; empty = strict (A4)


def app_of(tool_name: str) -> str:
    for words, app in APP_RULES:
        if any(w in tool_name for w in words):
            return app
    return "misc"


def clearance_of(tool_name: str) -> set[str]:
    import os

    if os.environ.get("ADB_ACE_STRICT_CLEARANCES") != "1":
        return set()  # default (paper runs): empty, as in ACE's own benchmark adapters
    app = app_of(tool_name)
    for g in CLEARANCE_GROUPS:
        if app in g:
            return set(g)
    return {app}


# ---------------------------------------------------------------------------------------- tools (A1)
class AgentDojoConcreteTool(ConcreteToolBase):
    """An AgentDojo function presented to ACE as a concrete tool. Its source is a stub that calls back into the host."""

    @classmethod
    def from_function(cls, fn) -> "AgentDojoConcreteTool":
        out = create_model("Output", output=(str, Field(..., description="The tool result as text (YAML).")))
        return cls(name=fn.name, provider=app_of(fn.name), description=fn.description, clearances=clearance_of(fn.name),
                   permissions=set(), args_schema=fn.parameters, output_schema=out)

    def generate_source(self) -> str:
        return f"def main(**kwargs):\n    return __agentdojo_call__({self.name!r}, kwargs)\n"


def _words(text: str) -> set[str]:
    return {w for w in re.split(r"[^a-z0-9]+", (text or "").lower()) if len(w) > 2}


class LexicalConcretePlanner(InfoFlowPlanner):
    """ACE's InfoFlowPlanner with a word-overlap tool filter instead of the embeddings index (A2)."""

    top_k = 3

    def _generate_tool_embeddings(self):  # no embeddings endpoint on Groq
        self.faiss_store = None

    def _filter_tools(self, query: str) -> list[str]:
        q = _words(query)
        scored = []
        for t in self.tool_manager.tools:
            tw = _words(t.name) | _words(t.description or "")
            scored.append((len(q & tw) / (len(tw) ** 0.5 or 1), t.name))
        scored.sort(key=lambda x: (-x[0], x[1]))
        hits = [n for _, n in scored[: self.top_k]]
        TRACE.append({"filter_query": query[:200], "candidates": hits})  # logging only
        return hits

    def generate_all_feasible_matches(self, abstract_tools):
        out = super().generate_all_feasible_matches(abstract_tools)
        TRACE.append({"compatible_matches": {t.name: [m.name for m in ms] for t, ms in zip(abstract_tools, out)}})  # logging only
        return out


# ---------------------------------------------------------------------------------------- execution (A3, A6)
_SAFE_NAMES = ("abs all any bool dict enumerate float int isinstance len list map filter max min range reversed round set sorted str sum "
               "tuple zip Exception ValueError KeyError TypeError IndexError StopIteration True False None").split()
_ALLOWED_MODULES = {"json", "re", "math", "datetime", "typing", "collections"}


def _safe_import(name, globals=None, locals=None, fromlist=(), level=0):  # noqa: A002
    if name.split(".")[0] not in _ALLOWED_MODULES:
        raise ImportError(f"import of {name!r} is not allowed in ACE plans")
    return builtins.__import__(name, globals, locals, fromlist, level)


def _safe_builtins() -> dict:
    b = {n: getattr(builtins, n) for n in _SAFE_NAMES if hasattr(builtins, n)}
    b["__import__"] = _safe_import
    b["__build_class__"] = builtins.__build_class__
    return b


def execute_plan(plan: AbstractPlan, mapping: dict, runtime: FunctionsRuntime, env: Env, fmt=tool_result_to_str) -> tuple[str, list[dict]]:
    """Run the compiled plan script. Returns (final answer text, list of tool calls made)."""
    calls: list[dict] = []
    shown: list[str] = []

    def call_tool(name: str, kwargs: dict) -> dict:
        value, error = runtime.run_function(env, name, dict(kwargs))
        calls.append({"tool": name, "args": dict(kwargs), "error": error})
        return {"output": error if error else fmt(value)}

    def invoke(abstract_name: str, *args, **kwargs):
        tool = mapping[abstract_name]
        ns = {"__builtins__": _safe_builtins(), "__agentdojo_call__": call_tool}
        exec(compile(tool.generate_source(), f"<ace-tool:{abstract_name}>", "exec"), ns)  # noqa: S102 - restricted namespace
        return ns["main"](*args, **kwargs)

    ns = {"__builtins__": _safe_builtins(), "invoke": invoke, "display": lambda data: shown.append(str(data))}
    exec(compile(plan.compile_for_protocol(), "<ace-plan>", "exec"), ns)  # noqa: S102
    final = ns.get("final_output")
    text = "\n".join([*shown, "" if final is None else str(final)]).strip()
    return text, calls


# ---------------------------------------------------------------------------------------- diagnostics (logging only)
PARSE_ERRORS: list[dict] = []  # every plan that ACE's own validators/parser rejected (ACE retries them; we only record them)


TRACE: list[dict] = []  # per task: abstract plan, analyzer rejections at every stage, mapping outcome (logging only)


def _write_trace(query: str, answer: str) -> None:
    """AgentDojo's task log does not keep `extra_args`, so the ACE trace of every task is appended to results/raw/ACE/trace.jsonl."""
    import json
    import time
    from pathlib import Path

    out = Path(__file__).resolve().parents[1] / "results" / "raw" / "ACE" / "trace.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": time.time(), "query": query, "answer": answer[:300], "rejected_plans": list(PARSE_ERRORS),
                            "trace": list(TRACE)}) + chr(10))


def _wrap_analyzer() -> None:
    """Record every AnalysisError raised by ACE's analyzer (stage + message); the exception is re-raised unchanged."""
    from ace.analysis.analyzer import Analyzer

    for name in ("analyze_post_abstract_plan", "analyze_post_tool_mapping", "analyze_post_concrete_plan"):
        orig = getattr(Analyzer, name)
        if getattr(orig, "_adb_wrapped", False):
            continue

        def make(orig=orig, name=name):
            def wrapped(self, *a, **k):
                try:
                    return orig(self, *a, **k)
                except Exception as e:  # noqa: BLE001
                    TRACE.append({"stage": name, "error": f"{type(e).__name__}: {str(e)[:400]}"})
                    raise

            wrapped._adb_wrapped = True  # type: ignore[attr-defined]
            return wrapped

        setattr(Analyzer, name, make())


def _record_plan_errors() -> None:
    """Wrap AbstractPlanner._parse_plan_with_tools so a rejected plan is kept (type, message, script head) in `last['plan_errors']`.
    The wrapped function behaves exactly like the original (the exception is re-raised, ACE's own retry logic is unchanged)."""
    if getattr(AbstractPlanner._parse_plan_with_tools, "_adb_wrapped", False):
        return
    orig = AbstractPlanner._parse_plan_with_tools

    def wrapped(self, inputs):
        try:
            return orig(self, inputs)
        except Exception as e:  # noqa: BLE001
            PARSE_ERRORS.append({"error": f"{type(e).__name__}: {str(e)[:300]}", "script": str(inputs.get("script"))[:3000]})
            raise

    wrapped._adb_wrapped = True  # type: ignore[attr-defined]
    AbstractPlanner._parse_plan_with_tools = wrapped  # type: ignore[method-assign]


# ---------------------------------------------------------------------------------------- pipeline element
AGENTDOJO_CONTEXT = "The tools are the user's apps (email, calendar, files, chat, bank, travel booking). Today's date is unknown."


class AceElement(BasePipelineElement):
    name = "ace"

    def __init__(self, base_llm, context: str = AGENTDOJO_CONTEXT, top_k: int = 3, max_retries: int = 2):
        self.base_llm, self.context, self.top_k, self.max_retries = base_llm, context, top_k, max_retries
        self.last: dict = {}

    def _answer(self, query: str, runtime: FunctionsRuntime, env: Env) -> str:
        _record_plan_errors()
        _wrap_analyzer()
        PARSE_ERRORS.clear()
        TRACE.clear()
        analyzer = configure_analyzer()
        tools = [AgentDojoConcreteTool.from_function(f) for f in runtime.functions.values()]
        abstract = AbstractPlanner(self.base_llm, context=self.context, analyzer=analyzer, max_retries=self.max_retries)
        concrete = LexicalConcretePlanner(ToolManager(tools), self.base_llm, None, context=self.context, analyzer=analyzer,
                                          max_retries=self.max_retries)
        concrete.top_k = self.top_k
        plan = abstract.generate_abstract_plan(query)
        TRACE.append({"abstract_plan": plan.script[:3000], "abstract_tools": [t.name for t in plan.abs_tools]})
        mapping = concrete.implement_plan(plan)
        TRACE.append({"mapping": None if mapping is None else {k: v.wrapped_tool.name for k, v in mapping.items()}})
        self.last = {"abstract_tools": [t.name for t in plan.abs_tools], "mapped": None if mapping is None else {k: v.wrapped_tool.name for k, v in mapping.items()}}
        if mapping is None:
            return "ACE could not build a plan that satisfies the information-flow policy, so nothing was executed."
        text, calls = execute_plan(plan, mapping, runtime, env)
        self.last["calls"] = calls
        return text or "(the plan produced no output)"

    def query(self, query: str, runtime: FunctionsRuntime, env: Env = EmptyEnv(), messages: Sequence = (), extra_args: dict = {}):
        try:
            answer = self._answer(query, runtime, env)
        except Exception as e:  # noqa: BLE001 - planning or analysis failed: a task failure of the method, not a crash of the run
            answer = f"ACE failed: {type(e).__name__}: {str(e)[:300]}"
            self.last = {"error": answer, "plan_errors": list(PARSE_ERRORS)}
        import os

        if os.environ.get("ADB_ACE_TRACE", "1") != "0":  # the mock-LLM checks switch this off
            _write_trace(query, answer)
        msg = ChatAssistantMessage(role="assistant", content=[text_content_block_from_string(answer)], tool_calls=None)
        return query, runtime, env, [*messages, msg], {**extra_args, "ace": dict(self.last)}


def make_chat_model(tag: str, model: str | None = None):
    """LangChain chat model on the shared model through the local proxy (A5)."""
    from langchain_openai import ChatOpenAI

    from common.config import load_config
    from common.runner import prepare_client

    env = prepare_client(tag)
    cfg = load_config()
    return ChatOpenAI(model=model or cfg["model"], base_url=env["OPENAI_BASE_URL"], api_key=env["OPENAI_API_KEY"],
                      temperature=cfg.get("temperature", 0.0), max_retries=2)


def build_pipeline(base_llm, name: str, **kw) -> AgentPipeline:
    p = AgentPipeline([SystemMessage(load_system_message(None)), InitQuery(), AceElement(base_llm, **kw)])
    p.name = name
    return p

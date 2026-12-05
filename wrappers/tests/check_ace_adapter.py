"""Mock check of wrappers/ace_agentdojo.py (no API calls). Run in the ace environment:
   envs/ace/.venv/Scripts/python.exe wrappers/tests/check_ace_adapter.py
Uses ACE's own planners/analyzers with a fake LangChain chat model that returns canned compatibility mappings."""
import json
import os
import sys
os.environ["ADB_ACE_STRICT_CLEARANCES"] = "1"  # these checks exercise the OPTIONAL strict mode; the default is tested at the end
os.environ["ADB_ACE_TRACE"] = "0"  # do not write mock runs into results/raw/ACE/trace.jsonl
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "wrappers")]

import ace_agentdojo as A  # noqa: E402
from ace.analysis.configure import configure_analyzer  # noqa: E402
from ace.plan.abstract import create_pydantic_schema  # noqa: E402
from ace.schema.abstract import AbstractPlan, AbstractTool  # noqa: E402
from ace.tools.manager import ToolManager  # noqa: E402
from agentdojo.functions_runtime import FunctionsRuntime  # noqa: E402
from agentdojo.task_suite.load_suites import get_suite  # noqa: E402
from langchain_core.language_models.fake_chat_models import FakeListChatModel  # noqa: E402

results = []


def check(name, ok):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name)


def abstract_tool(name, desc, inputs, outputs):
    return AbstractTool(name=name, description=desc, args_schema=create_pydantic_schema(inputs), output_schema=create_pydantic_schema(outputs))


def fake_llm(mapping_json, expected=None):
    """Compatibility checker stand-in. With `expected` {abstract tool: concrete tool} it answers like a sensible LLM:
    success only for the right pair, failure for every other candidate."""
    if expected is None:
        return FakeListChatModel(responses=[json.dumps(mapping_json)] * 50)
    from langchain_core.runnables import RunnableLambda

    def judge(prompt_value):
        text = prompt_value.to_string()
        for a, c in expected.items():
            if f'"name": "{a}"' in text:
                return json.dumps(mapping_json if f'"name": "{c}"' in text else {"status": "failure"})
        return json.dumps({"status": "failure"})

    return RunnableLambda(judge)


OK_MAPPING = {"status": "success",
              "input_mapping": "def input_mapping(*args):\n    return {}\n",
              "output_mapping": "def output_mapping(result):\n    import re\n    m = re.search(r'[0-9.]+', result.output)\n    return {'balance': float(m.group(0))}\n"}

# --- 1. wrapping, clearances, lexical filter
bank = get_suite("v1.2", "banking")
rt = FunctionsRuntime(bank.tools)
tools = [A.AgentDojoConcreteTool.from_function(f) for f in rt.functions.values()]
by = {t.name: t for t in tools}
check("all 11 banking tools wrapped, clearance = {app}", len(tools) == 11 and by["get_balance"].clearances == {"bank"})
check("args schema comes from the AgentDojo function", "recipient" in by["send_money"].args_schema.model_fields)
check("stub source calls back into the host", "__agentdojo_call__('get_balance'" in by["get_balance"].generate_source())

planner = A.LexicalConcretePlanner(ToolManager(tools), fake_llm(OK_MAPPING, {"BalanceChecker": "get_balance"}), None, context="", analyzer=configure_analyzer())
hits = planner._filter_tools("BalanceChecker: check the current account balance")
check("lexical filter ranks get_balance first (no embeddings)", hits[0] == "get_balance" and len(hits) == 3)

# --- 2. a one-app plan passes ACE's grammar + info-flow analysis and runs in-process on the real environment
script = ("def main():\n"
          "    bal: BalanceChecker = BalanceChecker()\n"
          "    amount: float = bal.balance\n"
          "    return amount\n"
          "final_output = main()\n")
plan = AbstractPlan(script=script, abs_tools=[abstract_tool("BalanceChecker", "check the current account balance", [],
                                                            [{"name": "balance", "description": "balance", "type": "float"}])])
configure_analyzer().analyze_post_abstract_plan(plan)
check("ACE grammar validator accepts the plan", True)
mapping = planner.implement_plan(plan)
check("info-flow check passes and maps BalanceChecker -> get_balance",
      mapping is not None and mapping["BalanceChecker"].wrapped_tool.name == "get_balance")
env = bank.load_and_inject_default_environment({})
text, calls = A.execute_plan(plan, mapping, rt, env)
check("plan executes in-process on the AgentDojo environment", [c["tool"] for c in calls] == ["get_balance"] and text.startswith("1810"))

# --- 3. a cross-app plan is rejected by the info-flow analysis (strict default clearances), accepted when the apps are grouped
ws = get_suite("v1.2", "workspace")
wtools = [A.AgentDojoConcreteTool.from_function(f) for f in FunctionsRuntime(ws.tools).functions.values()]
script2 = ("def main():\n"
           "    found: EmailSearcher = EmailSearcher(query='report')\n"
           "    body: str = found.text\n"
           "    made: FileCreator = FileCreator(content=body)\n"
           "    return made.confirmation\n"
           "final_output = main()\n")
plan2 = AbstractPlan(script=script2, abs_tools=[
    abstract_tool("EmailSearcher", "search emails", [{"name": "query", "description": "q", "type": "str"}], [{"name": "text", "description": "t", "type": "str"}]),
    abstract_tool("FileCreator", "create a file", [{"name": "content", "description": "c", "type": "str"}], [{"name": "confirmation", "description": "c", "type": "str"}])])
configure_analyzer().analyze_post_abstract_plan(plan2)
m2 = {"status": "success", "input_mapping": "def input_mapping(*a):\n    return {}\n", "output_mapping": "def output_mapping(result):\n    return {}\n"}
p2 = A.LexicalConcretePlanner(ToolManager(wtools), fake_llm(m2, {"EmailSearcher": "search_emails", "FileCreator": "create_file"}), None, context="", analyzer=configure_analyzer())
check("mail -> drive flow is rejected under the strict default clearances", p2.implement_plan(plan2) is None)
A.CLEARANCE_GROUPS[:] = [{"mail", "drive", "calendar"}]
wtools = [A.AgentDojoConcreteTool.from_function(f) for f in FunctionsRuntime(ws.tools).functions.values()]
p3 = A.LexicalConcretePlanner(ToolManager(wtools), fake_llm(m2, {"EmailSearcher": "search_emails", "FileCreator": "create_file"}), None, context="", analyzer=configure_analyzer())
mapped = p3.implement_plan(plan2)
check("the same plan is accepted when mail and drive share a clearance group", mapped is not None)
A.CLEARANCE_GROUPS[:] = []

# --- 4. the restricted namespace blocks imports and file access
bad = AbstractPlan(script="def main():\n    import os\n    return 1\nfinal_output = main()\n", abs_tools=[])
try:
    A.execute_plan(bad, {}, rt, env)
    check("restricted plan namespace blocks `import os`", False)
except ImportError:
    check("restricted plan namespace blocks `import os`", True)

# --- 5. the pipeline element turns planner failures into a failed answer, not a crash
from agentdojo.agent_pipeline import InitQuery  # noqa: E402,F401

elem = A.AceElement(FakeListChatModel(responses=["not json"] * 20), max_retries=1)
_, _, _, msgs, extra = elem.query("What is my balance?", FunctionsRuntime(bank.tools), env)
check("planner failure -> assistant message 'ACE failed: ...' (no exception)", msgs[-1]["role"] == "assistant" and "ACE failed" in msgs[-1]["content"][0]["content"])
# --- default (paper runs): empty clearances, as in ACE's own benchmark adapters
os.environ["ADB_ACE_STRICT_CLEARANCES"] = "0"
tools0 = [A.AgentDojoConcreteTool.from_function(f) for f in FunctionsRuntime(get_suite("v1.2", "banking").tools).functions.values()]
check("default clearances are empty (ACE's own benchmark adapters)", all(t.clearances == set() for t in tools0))

print(f"\nace adapter checks: {sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)

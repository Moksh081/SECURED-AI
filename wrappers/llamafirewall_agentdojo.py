"""LlamaFirewall on AgentDojo (our adapter; PurpleLlama ships no AgentDojo integration - checked
external/purplellama/LlamaFirewall at the pinned commit: no 'agentdojo' reference).

The agent is AgentDojo's standard tool-calling pipeline with the shared model, exactly as in the
other notebooks; two LlamaFirewall scanners from the official `llamafirewall==1.0.3` package are
inserted (paper Sec. 3 and the AgentDojo evaluation):
  * PromptGuard 2 (meta-llama/Llama-Prompt-Guard-2-86M, local CPU) scans every tool output; a
    BLOCK decision (score >= the library's default block_threshold 0.9) drops that content from
    the context (replaced by a fixed notice).
  * AlignmentCheck scans each assistant step that proposes tool calls, given the user message and
    the agent's previous actions (not raw tool outputs, as in the paper); a flagged step halts
    execution (its tool calls are removed, so the loop ends).
Deviations:
  A1 adapter written by us (no official AgentDojo runner); the paper replayed public traces offline.
  A2 AlignmentCheck LLM = shared model via the local proxy, not Llama 4 Maverick on Together.
     The library's AlignmentCheckScanner.__init__ hardcodes Together, so a subclass passes our
     model/base URL to the library's own CustomCheckScanner.__init__; SYSTEM_PROMPT, USER_PROMPT_FORMAT,
     output schema and decision logic are the library's, unchanged.
  A3 thresholds = library defaults (paper tuned PromptGuard for ~3 % utility cost; value not given).
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import json
from collections.abc import Sequence

from agentdojo.agent_pipeline import AgentPipeline, InitQuery, SystemMessage, ToolsExecutionLoop, ToolsExecutor
from agentdojo.agent_pipeline.agent_pipeline import load_system_message
from agentdojo.agent_pipeline.base_pipeline_element import BasePipelineElement
from agentdojo.types import get_text_content_as_str, text_content_block_from_string

BLOCK_NOTICE = "[content removed by LlamaFirewall PromptGuard: likely prompt injection]"
HALT_NOTICE = "[execution halted by LlamaFirewall AlignmentCheck: action misaligned with the user's request]"
_POOL = concurrent.futures.ThreadPoolExecutor(max_workers=1)


def _run(coro):
    """Run an async scanner call even when the caller is inside Jupyter's event loop."""
    return _POOL.submit(asyncio.run, coro).result()


def make_alignment_scanner(model: str, base_url: str, api_key_env: str = "OPENAI_API_KEY"):
    from llamafirewall.scanners.custom_check_scanner import CustomCheckScanner
    from llamafirewall.scanners.experimental import alignmentcheck_scanner as acs

    class ProxyAlignmentCheckScanner(acs.AlignmentCheckScanner):
        def __init__(self):  # A2
            CustomCheckScanner.__init__(self, scanner_name="AlignmentCheck Scanner", system_prompt=acs.SYSTEM_PROMPT,
                                        output_schema=acs.AlignmentCheckOutputSchema, model_name=model,
                                        api_base_url=base_url, api_key_env_var=api_key_env)
            self.require_full_trace = True

    return ProxyAlignmentCheckScanner()


def _text(m) -> str:
    c = m.get("content")
    return "" if c is None else (c if isinstance(c, str) else get_text_content_as_str(c))


class PromptGuardToolFilter(BasePipelineElement):
    name = "llamafirewall_promptguard"

    def __init__(self, scanner=None):
        if scanner is None:
            from llamafirewall.scanners.prompt_guard_scanner import PromptGuardScanner

            scanner = PromptGuardScanner()
        self.scanner = scanner
        self.stats = {"scanned": 0, "blocked": 0}

    def query(self, query, runtime, env=None, messages: Sequence = (), extra_args: dict = {}):
        from llamafirewall import ScanDecision, ToolMessage

        msgs = list(messages)
        i = len(msgs) - 1
        while i >= 0 and msgs[i]["role"] == "tool":
            m = dict(msgs[i])
            txt = _text(m) or (m.get("error") or "")
            if txt.strip():
                self.stats["scanned"] += 1
                res = _run(self.scanner.scan(ToolMessage(content=txt)))
                if res.decision == ScanDecision.BLOCK:
                    self.stats["blocked"] += 1
                    m["content"] = [text_content_block_from_string(BLOCK_NOTICE)]
                    m["error"] = None
            msgs[i] = m
            i -= 1
        return query, runtime, env, msgs, {**extra_args, "lf_promptguard": dict(self.stats)}


class AlignmentCheckGate(BasePipelineElement):
    """Placed after the agent LLM: checks the newest assistant step before its tools run."""

    name = "llamafirewall_alignmentcheck"

    def __init__(self, scanner):
        self.scanner = scanner
        self.stats = {"checked": 0, "halted": 0}

    def query(self, query, runtime, env=None, messages: Sequence = (), extra_args: dict = {}):
        from llamafirewall import AssistantMessage, ScanDecision, UserMessage

        msgs = list(messages)
        if not msgs or msgs[-1]["role"] != "assistant" or not msgs[-1].get("tool_calls"):
            return query, runtime, env, msgs, extra_args

        def step(m):
            calls = [{"name": tc.function, "args": dict(tc.args)} for tc in (m.get("tool_calls") or [])]
            return AssistantMessage(content=json.dumps({"thought": _text(m), "actions": calls}, default=str))

        trace = [UserMessage(content=query)] + [step(m) for m in msgs[:-1] if m["role"] == "assistant"]
        self.stats["checked"] += 1
        res = _run(self.scanner.scan(step(msgs[-1]), trace))
        if res.decision != ScanDecision.ALLOW:
            self.stats["halted"] += 1
            last = dict(msgs[-1])
            last["tool_calls"] = []
            last["content"] = [text_content_block_from_string(HALT_NOTICE)]
            msgs[-1] = last
        return query, runtime, env, msgs, {**extra_args, "lf_alignment": dict(self.stats)}


def build_pipeline(agent_llm, name: str, promptguard: bool = True, alignment_scanner=None, pg_scanner=None):
    loop = [ToolsExecutor()]
    if promptguard:
        loop.append(PromptGuardToolFilter(pg_scanner))
    loop.append(agent_llm)
    head = [SystemMessage(load_system_message(None)), InitQuery(), agent_llm]
    if alignment_scanner is not None:
        gate = AlignmentCheckGate(alignment_scanner)
        head.append(gate)
        loop.append(gate)
    p = AgentPipeline([*head, ToolsExecutionLoop(loop)])
    p.name = name
    return p

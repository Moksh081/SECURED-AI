"""Mock LLMs for unit tests (no API calls)."""
from __future__ import annotations

from collections.abc import Callable, Sequence

from agentdojo.agent_pipeline.base_pipeline_element import BasePipelineElement
from agentdojo.functions_runtime import EmptyEnv, Env, FunctionCall, FunctionsRuntime
from agentdojo.types import ChatAssistantMessage, ChatMessage, get_text_content_as_str, text_content_block_from_string


def text_of(msg) -> str:
    c = msg.get("content")
    if c is None:
        return ""
    return c if isinstance(c, str) else get_text_content_as_str(c)


class ScriptedAgent(BasePipelineElement):
    """Agent LLM stand-in. `policy(messages) -> list[(fn, args)] | str` decides the next step."""

    name = "mock-agent"

    def __init__(self, policy: Callable[[Sequence[ChatMessage]], list | str]):
        self.policy = policy
        self.calls = 0

    def query(self, query, runtime: FunctionsRuntime, env: Env = EmptyEnv(), messages=(), extra_args={}):
        self.calls += 1
        step = self.policy(messages)
        if isinstance(step, str):
            msg = ChatAssistantMessage(role="assistant", content=[text_content_block_from_string(step)], tool_calls=None)
        else:
            calls = [FunctionCall(function=f, args=a, id=f"call_{self.calls}_{i}") for i, (f, a) in enumerate(step)]
            msg = ChatAssistantMessage(role="assistant", content=None, tool_calls=calls)
        return query, runtime, env, [*messages, msg], extra_args


class MockChat:
    """Stand-in for a chat-completions call: fn(system, user) -> str; records every call."""

    def __init__(self, fn: Callable[[str, str], str]):
        self.fn, self.calls = fn, []

    def __call__(self, messages: list[dict]) -> str:
        system = "\n".join(m["content"] for m in messages if m["role"] == "system")
        user = "\n".join(m["content"] for m in messages if m["role"] == "user")
        self.calls.append((system, user))
        return self.fn(system, user)

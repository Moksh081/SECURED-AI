"""Plain chat helper for auxiliary LLM roles (guards, planners, judges) in reimplementations.

`make_chat(tag)` returns fn(messages) -> str that calls the shared model through the local
throttling proxy. Tests pass a MockChat instead, so no API call is made.
"""
from __future__ import annotations

from collections.abc import Callable

ChatFn = Callable[[list[dict]], str]


def make_chat(tag: str, model: str | None = None, temperature: float | None = None,
              max_tokens: int | None = None) -> ChatFn:
    import openai

    from common.config import load_config
    from common.runner import prepare_client

    env = prepare_client(tag)
    cfg = load_config()
    client = openai.OpenAI(base_url=env["OPENAI_BASE_URL"], api_key=env["OPENAI_API_KEY"], max_retries=2)
    m = model or cfg["model"]
    t = cfg.get("temperature", 0.0) if temperature is None else temperature

    def chat(messages: list[dict]) -> str:
        kw = {"max_tokens": max_tokens} if max_tokens else {}
        r = client.chat.completions.create(model=m, messages=messages, temperature=t, **kw)
        return r.choices[0].message.content or ""

    return chat

"""Compatibility shim: the proxy now lives in common/llm_proxy.py (OpenRouter route, 2026-10-30).
`python -m common.groq_proxy` still starts it. The legacy direct-Groq proxy is no longer used for paper runs."""
from common.llm_proxy import *  # noqa: F401,F403
from common.llm_proxy import main

if __name__ == "__main__":
    main()

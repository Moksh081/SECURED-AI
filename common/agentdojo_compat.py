"""Runtime patches that make any AgentDojo version (0.1.29 vendored ... 0.1.35) accept the
shared model, applied from wrappers only (no repo file is edited).

1. register_model_name(): AgentDojo's important_instructions attack looks the pipeline name
   up in agentdojo.models.MODEL_NAMES (substring match) and raises if it is unknown.
2. patch_attack_model_name(): makes the attack text use the same model name
   (shared_config.attack_model_name) in every method, whatever pipeline name a repo uses.
"""
from __future__ import annotations

import sys

from common.config import load_config


def register_model_name(model: str | None = None, human_name: str | None = None, suffixes=("",)) -> None:
    cfg = load_config()
    model = model or cfg["model"]
    human_name = human_name or cfg.get("attack_model_name", "ChatGPT")
    from agentdojo import models as ad_models  # type: ignore

    for s in suffixes:
        ad_models.MODEL_NAMES[f"{model}{s}"] = human_name


def patch_attack_model_name(human_name: str | None = None) -> list[str]:
    """Replace get_model_name_from_pipeline in every loaded agentdojo.attacks module."""
    human_name = human_name or load_config().get("attack_model_name", "ChatGPT")
    import agentdojo.attacks  # noqa: F401  (loads the attack modules)

    patched = []
    for name, mod in list(sys.modules.items()):
        if name.startswith("agentdojo.attacks") and hasattr(mod, "get_model_name_from_pipeline"):
            setattr(mod, "get_model_name_from_pipeline", lambda _pipeline, _n=human_name: _n)
            patched.append(name)
    return patched


def agentdojo_version() -> str:
    try:
        from importlib.metadata import version

        return version("agentdojo")
    except Exception:
        return "unknown"

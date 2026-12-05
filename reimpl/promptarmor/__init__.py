"""PromptArmor (Shi et al., arXiv 2507.15219) reimplemented as an AgentDojo pipeline element.
Source label for all results: reimplementation."""
from .defense import GUARD_SYSTEM_PROMPT, PromptArmorSanitizer, build_pipeline, fuzzy_remove, parse_guard_output

__all__ = ["GUARD_SYSTEM_PROMPT", "PromptArmorSanitizer", "build_pipeline", "fuzzy_remove", "parse_guard_output"]

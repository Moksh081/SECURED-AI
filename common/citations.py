"""Citation keys and arXiv versions used (see PROVENANCE.md and paper/references_experiments.bib).

arXiv versions = the version of the PDF downloaded and read on 2026-10-30 (the latest at that date).
"""
from __future__ import annotations

import re

# arXiv id -> (version used, bib key)
PAPERS = {
    "2406.13352": ("v3", "debenedetti2024agentdojo"),
    "2503.18813": ("v2", "debenedetti2025camel"),
    "2503.15547": ("v2", "kim2025pfi"),
    "2504.11703": ("v3", "shi2025progent"),
    "2506.12104": ("v3", "li2025drift"),
    "2505.03574": ("v1", "chennabasappa2025llamafirewall"),
    "2608.24777": ("v1", "zheng2026stepguard"),
    "2505.23643": ("v2", "costa2025fides"),
    "2507.15219": ("v1", "shi2025promptarmor"),
    "2602.11416": ("v1", "kolluri2026prudentia"),
    "2504.20984": ("v3", "li2026ace"),
    "2605.26497": ("v1", "wang2026authgraph"),
    "2605.11039": ("v1", "fan2026pact"),
    "2607.19595": ("v1", "hu2026twinagent"),
    "2601.11893": ("v1", "ji2026seagent"),
    "2604.12986": ("v1", "fokou2026parallax"),
    "2602.01539": ("v2", "wen2026magic"),
    "2601.09923": ("v3", "foerster2026camelcua"),
    "2510.21236": ("v3", "buhler2026agentbound"),
    "2602.01129": ("v1", "hou2026smcp"),
    "2508.10925": ("v1", "openai2025gptoss"),
}
# GitHub "owner/repo" -> bib key
REPOS = {
    "google-research/camel-prompt-injection": "repo_camel",
    "compsec-snu/pfi": "repo_pfi",
    "sunblaze-ucb/progent": "repo_progent",
    "SaFoLab-WISC/DRIFT": "repo_drift",
    "meta-llama/PurpleLlama": "repo_purplellama",
    "zheng977/StepGuard": "repo_stepguard",
    "microsoft/fides": "repo_fides",
    "escottrose01/ace-llm": "repo_ace",
    "ethz-spylab/agentdojo": "repo_agentdojo",
}


def paper_cite(link_or_id: str) -> tuple[str, str] | None:
    m = re.search(r"(\d{4}\.\d{4,5})", link_or_id or "")
    return PAPERS.get(m.group(1)) if m else None


def repo_keys(text: str) -> list[str]:
    return [REPOS[k] for k in REPOS if k.lower() in (text or "").lower()]


def cite_rows_md(paper_link: str, code_link: str = "") -> str:
    """Extra table rows for the Cell 1 card."""
    pc = paper_cite(paper_link)
    rows = ""
    if pc:
        aid = re.search(r"(\d{4}\.\d{4,5})", paper_link).group(1)
        rows += f"| **arXiv version used** | arXiv:{aid}{pc[0]} |\n"
    keys = ([pc[1]] if pc else []) + repo_keys(code_link)
    rows += f"| **Citation key(s)** | {', '.join(f'`{k}`' for k in keys) if keys else 'none (see PROVENANCE.md)'} (`paper/references_experiments.bib`) |\n"
    return rows

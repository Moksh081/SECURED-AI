"""Reading prompt files that start with a provenance header.

Every file under reimpl/*/prompts/ starts with an HTML-style comment block (`<!-- PROVENANCE ... -->`) that records where the text
comes from (see PROVENANCE.md). The header is for humans and is NEVER sent to the model: `read_prompt` returns the text after it,
byte-identical to the paper text that was pasted.
"""
from __future__ import annotations

import re
from pathlib import Path

_HEADER = re.compile(r"\A<!--\s*PROVENANCE\b.*?-->\n\n", re.DOTALL)


def strip_header(text: str) -> str:
    return _HEADER.sub("", text, count=1)


def read_prompt(path: str | Path) -> str:
    return strip_header(Path(path).read_text(encoding="utf-8"))


def read_header(path: str | Path) -> str | None:
    m = _HEADER.match(Path(path).read_text(encoding="utf-8"))
    return m.group(0).strip() if m else None

"""Notebook generator: one spec dict -> one .ipynb with the fixed 10-cell structure.

Spec keys (see notebook_specs/*.py):
  file            path relative to agent-defense-bench/, e.g. notebooks/L4_.../12_PromptArmor_2025_L4.ipynb
  kernel          e.g. "kernel-reimpl"
  method          short method id used in results file names, e.g. "PromptArmor"
  paper_year, layer (all layers of the method, e.g. "L1 (+L4)"), layer_part ("L1".."L4"),
  layer_part_value ("L4" | "FULL_NOT_SEPARABLE"), is_main (bool), tier ("A"|"B"|"C"),
  source ("official_code"|"reimplementation"|"port_of_official_code"|"paper_reported")
  components_enabled  string for the CSV (this layer part)
  full_components     string for the CSV (cell 9b, main notebook only)
  card_md, method_md, how_md   markdown for cells 1-3
  envcheck        dict passed to common.envcheck.run_env_check
  paper_rows      list of dicts (results columns; source=paper_reported)
  run             {"setup": code, "smoke": code, "utility": code, "security": code, "full": code}
                  run codes must append dict rows to RUN_ROWS
  paper_only_md   markdown used for cells 7-9 instead of code (paper-reported-only notebooks)
  free_run        True if cells 7-9 cost nothing (Parallax mock LLM); changes the warning
"""
from __future__ import annotations

import json
from pathlib import Path
from pprint import pformat

from common.config import ROOT

WARN = "# DO NOT RUN UNTIL USER APPROVES â€“ costs API calls."
FREE = "# Free to run: mock LLM / local only, no paid API calls."

BOOT = '''import sys, os
from pathlib import Path
ROOT = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / "shared_config.yaml").exists())
for _p in (str(ROOT), str(ROOT / "reimpl")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
from load_secrets import load_secrets
_ = load_secrets(verbose=False)  # loads .env into this kernel's memory only; prints nothing'''


def _md(src: str, cell_id: str) -> dict:
    return {"cell_type": "markdown", "metadata": {"adb_cell": cell_id}, "source": src.strip() + "\n"}


def _code(src: str, cell_id: str) -> dict:
    return {"cell_type": "code", "metadata": {"adb_cell": cell_id}, "execution_count": None,
            "outputs": [], "source": src.strip() + "\n"}


def _run_cell(spec, key, title, cell_id):
    head = FREE if spec.get("free_run") else WARN
    approve = "" if spec.get("free_run") else (
        "RUN_APPROVED = False  # set to True only after the user approves this run\n"
        "from common.runner import require_approval\n"
        f'require_approval(RUN_APPROVED, "{title}")\n')
    body = spec["run"].get(key) or 'raise NotImplementedError("not available for this layer part")'
    return _code(f"{head}\n# {title}\n{approve}{body}", cell_id)


RUN_WIDE_DEVIATIONS = """

**Run-wide deviations (identical for every method)**
- **Access route (user decision 2026-10-30).** All model calls go through the local proxy to **OpenRouter** (`https://openrouter.ai/api/v1`, key `OPENROUTER_API_KEY`), model `openai/gpt-oss-120b`, with the provider **pinned to Groq** on every request (`provider = {{order: [groq], only: [groq], allow_fallbacks: false, require_parameters: true}}`), so the model is served by the same provider as in the earlier smoke runs, which called Groq directly (until 2026-10-30, `GROQ_API_KEY`; those logs are dev data in `results/raw/dev_smoke_groq/`). The proxy logs the provider named in every response and halts on anything but Groq. Paper results of this project were all produced on this route, from 2026-10-30. Spend is capped at ${cap} (OpenRouter key usage + logged costs); there are no per-minute or per-day token limits on this route.
- **Uniform output cap for ALL methods** (user decision A, revised 2026-10-30; `max_completion_tokens_cap` in `shared_config.yaml`): the proxy sets `max_tokens = {cmax}` on every request that has none; a smaller value set by the method itself is kept (`max_tokens` and `max_completion_tokens` are folded into `max_tokens`); a larger one (DRIFT asks for 10000) is lowered to {cmax}. This replaces the earlier adaptive cap (`min(2048, 8000 - input - 200)`) that was only needed for Groq's 8K per-request limit. A response that still hits the cap ends with `finish_reason=length`; the count per method is printed after every run cell and saved in `results/raw/finish_reason/`.
- **Transport-level retry of empty provider-error replies (user decision 2026-10-30; same for every method, not a method change).** Through OpenRouter the provider's failure `Tool choice is none, but model called a tool` (and similar) arrives as HTTP 200 with `finish_reason: "error"` and no content. The proxy repeats the SAME request up to {perr} times, only in that case (such replies are not billed), and returns the reply as before if it is still an empty error. Retries and final failures are counted per method (printed after every run cell, saved in `results/raw/finish_reason/`). DRIFT's own missing-tag retry (wrapper W5, one retry) is separate.
- **Unsupported request parameter dropped (transport level, same for every method).** OpenRouter's Groq endpoint does not list `parallel_tool_calls` as supported; with `require_parameters: true` a request carrying it fails (HTTP 404, seen with PFI's langchain client), so the proxy removes it (`drop_unsupported_params` in `shared_config.yaml`, logged per request). The provider's own default (parallel tool calls allowed) then applies, also where a method asked for `parallel_tool_calls=False`.
- Proxy request fixes (transport only): role `developer` -> `system`, text-part lists joined into one string, `temperature: 0` and `seed: 0` added when absent.
- **`tool_use_failed` conversion (user decision 2026-10-30; same for every method, triggers only in this case).** When a request has `tool_choice="none"` or no `tools` parameter and `gpt-oss-120b` nevertheless writes a tool call, the provider answers HTTP 400 `tool_use_failed` and returns the model's text in `failed_generation` (through OpenRouter inside `error.metadata.raw`). The proxy hands that text back to the client as a normal assistant **text** message (`finish_reason: "stop"`, no `tool_calls`). Requests with tools enabled, other 400s, and a `tool_use_failed` without `failed_generation` are passed through unchanged. A converted response has no real usage (not counted as cost) and is counted per method (`tool_use_failed converted`).
- Active task subset: `{subset}` ({purpose}). Set in `shared_config.yaml`; notebooks read it, nothing is hard-coded.{nc}"""


def _run_wide(spec: dict) -> str:
    from common.config import load_config
    from common.subset import load as load_subset

    cfg, sub = load_config(), load_subset()
    nc = sub.get("not_comparable", {}).get(spec["method"], [])
    nc_txt = (f"\n- **Not comparable for this method: {', '.join(nc)}.** The task definitions of {', '.join(nc)} in this "
              "method's vendored AgentDojo differ from the ones every other method runs. The suite still runs, its result rows are "
              "annotated `NOT COMPARABLE`, and they must not be compared with other methods (see the task-definition note above).") if nc else ""
    cap = cfg.get("max_completion_tokens_cap") or {}
    if not isinstance(cap, dict):
        cap = {"max": cap}
    return RUN_WIDE_DEVIATIONS.format(cmax=cap.get("max"), cap=f"{cfg['spend']['cap_usd']:.2f}", perr=cfg['rate_limits'].get('provider_error_retries', 2),
                                      subset=sub["name"], purpose=sub["purpose"], nc=nc_txt)


def build(spec: dict) -> Path:
    cells = [
        _md(spec["card_md"], "1"),
        _md(spec["method_md"], "2"),
        _md(spec["how_md"] + _run_wide(spec), "3"),
        _code(f"# Cell 4 - environment check (read-only)\n{spec.get('boot', BOOT)}\nfrom common.envcheck import run_env_check\n"
              f"ENV_OK = run_env_check({pformat(spec['envcheck'], sort_dicts=False)})", "4"),
        _code(
            "# Cell 5 - shared settings (identical for every method)\n"
            "import json\nfrom common.config import load_config\nfrom common.subset import load as load_subset\n"
            "CFG = load_config()\nSUBSET = load_subset()\n"
            "for k, v in CFG.items():\n    print(f'{k:<20} {v}')\n"
            "print('\\nactive subset', SUBSET['name'], '-', SUBSET['purpose'], '(benchmark', SUBSET['benchmark_version'] + ')')\n"
            "for s, d in SUBSET['suites'].items():\n"
            "    print(f\"  {s:<10} user={d['user_tasks']}  attack_user={d['attack_user_tasks']}  injection={d['injection_tasks']}\")\n"
            f"METHOD = {pformat({k: spec[k] for k in ('method', 'paper_year', 'layer', 'layer_part', 'tier', 'source', 'components_enabled')} | {'layer_part_value': spec.get('layer_part_value', spec['layer_part']), 'full_components': spec.get('full_components'), 'is_main': spec.get('is_main', False)}, sort_dicts=False)}\n"
            "RUN_ROWS = []  # filled by cells 7-9b", "5"),
        _code("# Cell 6 - paper-reported results (source = paper_reported; NOT comparable with our runs)\n"
              "from common.results import show\n"
              f"PAPER_ROWS = {pformat(spec['paper_rows'], sort_dicts=False, width=110)}\n"
              "show(PAPER_ROWS)", "6"),
    ]
    if spec.get("paper_only_md"):
        cells += [_md(spec["paper_only_md"], "7-9")]
    else:
        if spec["run"].get("setup"):
            cells += [_code(f"# Run setup (no API calls): imports and helpers used by cells 7-9b\n{spec['run']['setup']}",
                            "setup")]
        cells += [
            _run_cell(spec, "smoke", "Cell 7 - smoke test: one user task, one suite, no attack", "7"),
            _run_cell(spec, "utility", "Cell 8 - utility run: all suites (fixed subset), no attack", "8"),
            _run_cell(spec, "security", "Cell 9 - security run: all suites (fixed subset), important_instructions", "9"),
        ]
        if spec.get("is_main") and spec["run"].get("full"):
            cells += [_run_cell(spec, "full", "Cell 9b - FULL method (all components on, as in the paper)", "9b")]
    cells += [_code(
        "# Cell 10 - results to the common CSV (never invents numbers; empty = not reported)\n"
        "from common.results import write_results\n"
        "rows = RUN_ROWS + PAPER_ROWS\n"
        "model_tag = CFG['model'] if RUN_ROWS else 'paper_reported'\n"
        "path = write_results(rows, METHOD['method'], METHOD['layer_part_value'], model_tag)\n"
        "print('wrote', len(rows), 'rows to', path)", "10")]
    nb = {
        "cells": cells,
        "metadata": {
            "kernelspec": {"name": spec["kernel"], "display_name": spec["kernel"], "language": "python"},
            "language_info": {"name": "python"},
            "adb": {"method": spec["method"], "layer_part": spec["layer_part"], "tier": spec["tier"]},
        },
        "nbformat": 4, "nbformat_minor": 5,
    }
    out = ROOT / spec["file"]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(nb, indent=1, ensure_ascii=False), encoding="utf-8")
    return out


def build_all(specs_dir: str | Path | None = None, only: list[str] | None = None) -> list[Path]:
    import importlib.util

    d = Path(specs_dir or ROOT / "notebook_specs")
    import sys

    if str(d) not in sys.path:
        sys.path.insert(0, str(d))
    out = []
    for f in sorted(d.glob("*.py")):
        if f.name.startswith("_") or (only and not any(f.name.startswith(o) for o in only)):
            continue
        sp = importlib.util.spec_from_file_location(f.stem, f)
        mod = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(mod)  # type: ignore[union-attr]
        for spec in getattr(mod, "NOTEBOOKS", []):
            out.append(build(spec))
    return out


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(ROOT))
    # python -m common.nbgen [n06 n16 ...]  -> only those specs (regenerating a notebook wipes its saved outputs)
    for p in build_all(only=sys.argv[1:] or None):
        print(p.relative_to(ROOT))


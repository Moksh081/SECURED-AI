"""Shared building blocks for notebook specs."""
from __future__ import annotations

LAYER_DIRS = {
    "L1": "notebooks/L1_Architecture_Isolation",
    "L2": "notebooks/L2_Sandboxing",
    "L3": "notebooks/L3_Human_in_the_Loop",
    "L4": "notebooks/L4_Guardrail_Classifiers",
}
LAYER_NAMES = {"L1": "Architecture isolation", "L2": "Sandboxing", "L3": "Human-in-the-loop",
               "L4": "Guardrail classifiers"}


def nb_path(base: str, part: str) -> str:
    return f"{LAYER_DIRS[part]}/{base}_{part}.ipynb"


def _cite_rows(paper_link, code_link):
    import sys
    from pathlib import Path
    root = str(Path(__file__).resolve().parents[1])
    if root not in sys.path:
        sys.path.insert(0, root)
    from common.citations import cite_rows_md
    return cite_rows_md(paper_link, code_link)


def card(*, title, authors, year_venue, paper_link, code_link, license, layers_md, tier, part, base, parts,
         extra="") -> str:
    others = [p for p in parts if p != part]
    links = ", ".join(f"[{p}](../{LAYER_DIRS[p].split('/')[-1]}/{base}_{p}.ipynb)" for p in others) or "none (single-layer method)"
    return f"""# {title}

| | |
|---|---|
| **Authors** | {authors} |
| **Year / venue** | {year_venue} |
| **Paper** | {paper_link} |
{_cite_rows(paper_link, code_link)}| **Official code** | {code_link} |
| **Code license** | {license} |
| **Tier** | {tier} |
| **This notebook's layer part** | **{part}** ({LAYER_NAMES[part]}) |
| **Other layer-part notebooks** | {links} |

**Defense layers**
{layers_md}
{extra}"""


ENV_REIMPL = {
    "kernel": "kernel-reimpl", "python": "==3.12",
    "imports": [["agentdojo", "agentdojo"], ["openai", "openai"], ["yaml", "pyyaml"], ["pandas", "pandas"]],
    "agentdojo": "0.1.35", "keys": ["OPENROUTER_API_KEY"], "optional_keys": ["SSL_CERT_FILE"], "gpu": "info",
}


def reimpl_env(pkg: str, extra_imports=()) -> dict:
    e = dict(ENV_REIMPL)
    e["imports"] = ENV_REIMPL["imports"] + [[pkg, None], *extra_imports]
    e["repo"] = f"reimpl/{pkg}"
    return e


NC_HELPER = '''def annotate_not_comparable(rows):
    """Suites listed under `not_comparable` for this method in the active subset (shared_config.yaml)."""
    nc = SUBSET.get("not_comparable", {{}}).get("{method}", [])
    for r in rows:
        if r.get("suite") in nc:
            r["notes"] = (r.get("notes") or "") + " | NOT COMPARABLE with other methods: task definitions differ in this method's vendored AgentDojo (see Cell 3)"
        elif r.get("suite") == "all" and nc:
            r["notes"] = (r.get("notes") or "") + " | 'all' includes non-comparable suite(s): " + ", ".join(nc)'''


def inprocess_run(method: str, part_value: str, build_expr: str, components: str, tier: str, source: str,
                  layer: str, year: int, notes: str = "", agentdojo_version: str = "0.1.35") -> dict:
    """Run-cell code for pipelines we build in-process (Tier C / adapters / ports).
    build_expr: Python expression returning an AgentDojo pipeline; may use TAG and MODE."""
    setup = f'''import time
from common.runner import collect_rows, logdir_for, run_agentdojo_inprocess, selection
from common.agentdojo_compat import agentdojo_version, register_model_name
from common.results import show
from common.usage_stats import report_finish_reasons
register_model_name()  # shared model name known to AgentDojo's attack (wrapper, no repo edit)
BASE = dict(method="{method}", paper_year={year}, layer="{layer}", tier="{tier}", source="{source}",
            model=CFG["model"], benchmark="agentdojo " + SUBSET["benchmark_version"],
            agentdojo_version=agentdojo_version(), notes="{notes}")
{NC_HELPER.format(method=method)}

def run_mode(mode, part_value, components):
    TAG = "{method.lower()}_" + part_value.lower()
    pipeline = {build_expr}
    t0 = time.time()
    logdir = logdir_for("{method}", part_value, mode)
    run_agentdojo_inprocess(pipeline, mode, logdir)
    rows = collect_rows(logdir, mode, dict(BASE, layer_part=part_value, components_enabled=components))
    annotate_not_comparable(rows)
    RUN_ROWS.extend(rows)
    print(f"{{mode}}: {{time.time() - t0:.0f}}s; logs in {{logdir}}")
    report_finish_reasons(TAG, since=t0)  # responses cut at the output cap (proxy log)
    return show(rows)'''
    run = {
        "setup": setup,
        "smoke": f'run_mode("smoke", "{part_value}", "{components}")',
        "utility": f'run_mode("utility", "{part_value}", "{components}")',
        "security": f'run_mode("security", "{part_value}", "{components}")',
    }
    return run


def subprocess_run(method: str, year: int, layer: str, tier: str, agentdojo_version: str, cmd_fn_src: str,
                   parts: dict, notes: str = "", hitl_glob: str | None = None) -> dict:
    """Run-cell code for official-code methods launched as a subprocess per suite.

    cmd_fn_src: source of `def build_cmd(mode, opts, suite, sel, logdir) -> (argv, cwd, extra_env)`.
    parts: {"smoke"/"utility"/"security"/"full": (part_value, components, opts_dict)}.
    """
    setup = f'''import time, json
from pathlib import Path
from common.runner import collect_rows, logdir_for, run_subprocess, selection
from common.results import show
from common.usage_stats import report_finish_reasons
ENVS = ROOT / "envs"
BASE = dict(method="{method}", paper_year={year}, layer="{layer}", tier="{tier}", source="official_code",
            model=CFG["model"], benchmark="agentdojo " + SUBSET["benchmark_version"],
            agentdojo_version="{agentdojo_version}", notes="{notes}")

{cmd_fn_src}

def hitl_load(logdir):
    files = list(Path(logdir).rglob("{hitl_glob or 'hitl*.jsonl'}"))
    reqs = [json.loads(l)["hitl_requests"] for f in files for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
    return (sum(reqs) / len(reqs)) if reqs else None

{NC_HELPER.format(method=method)}

def run_mode(mode, part_value, components, opts):
    t0 = time.time()
    run_kind = "security" if mode == "security" else mode
    logdir = logdir_for("{method}", part_value, run_kind)
    collect = logdir
    for suite, sel in selection(run_kind).items():
        res = build_cmd(run_kind, opts, suite, sel, logdir)
        argv, cwd, extra = res[:3]
        collect = res[3] if len(res) > 3 else logdir
        rc = run_subprocess(argv, cwd, tag="{method.lower()}_" + part_value.lower(), extra_env=extra,
                            log_name=f"{{part_value}}_{{run_kind}}_{{suite}}.log")
        if rc != 0:
            print(f"!! {{suite}}: exit code {{rc}} - see log; finished tasks are kept, re-run to resume")
    rows = collect_rows(collect, run_kind, dict(BASE, layer_part=part_value, components_enabled=components))
    hl = hitl_load(collect)
    for r in rows:
        r["hitl_load"] = hl
    annotate_not_comparable(rows)
    RUN_ROWS.extend(rows)
    print(f"{{mode}}: {{time.time() - t0:.0f}}s; logs in {{logdir}}")
    report_finish_reasons("{method.lower()}_" + part_value.lower(), since=t0)  # responses cut at the output cap
    return show(rows)'''
    run = {"setup": setup}
    for key, (pv, comp, opts) in parts.items():
        mode = "security" if key == "full" else key
        run[key] = f'run_mode("{mode}", "{pv}", "{comp}", {opts!r})'
        if key == "full":  # full method: utility + security
            run[key] = (f'run_mode("utility", "{pv}", "{comp}", {opts!r})\n'
                        f'run_mode("security", "{pv}", "{comp}", {opts!r})')
    return run


def paper_row(**kw) -> dict:
    kw.setdefault("source", "paper_reported")
    return kw


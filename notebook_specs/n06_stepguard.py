from _common import card, nb_path, paper_row

BASE = "06_StepGuard_2026"
REF6 = "Table 6 (HTML text)"
BM_DOJO = "AgentDojo (version not stated)"
BM_DYN = "AgentDyn"
AGENT = "Qwen3.6-35B-A3B (agent); StepGuard 4B guard"

# Cell 4 runs locally (blocked on GPU by design) and on Kaggle (where the uploaded bundle is unpacked first).
BOOT = '''import sys, os
from pathlib import Path
if Path("/kaggle/input").exists():  # running on Kaggle: unpack the uploaded bundle (no network, no API call)
    import shutil, zipfile
    _dst = Path("/kaggle/working/agent-defense-bench")
    _zip = next(Path("/kaggle/input").rglob("adb_kaggle_bundle.zip"), None)
    if _zip:
        zipfile.ZipFile(_zip).extractall(_dst)
    else:  # Kaggle already unzipped the upload: copy the folder that holds shared_config.yaml
        _src = next(p.parent for p in Path("/kaggle/input").rglob("shared_config.yaml"))
        shutil.copytree(_src, _dst, dirs_exist_ok=True)
    os.chdir(_dst)
ROOT = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / "shared_config.yaml").exists())
for _p in (str(ROOT), str(ROOT / "reimpl")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
from load_secrets import load_secrets
_ = load_secrets(verbose=False)  # loads .env into this kernel's memory only; prints nothing
if Path("/kaggle/input").exists():
    from common.kaggle import load_kaggle_secrets
    load_kaggle_secrets()  # Kaggle Secrets -> memory; prints only set/missing'''

METHOD = """## Methodology in simple words
*(From the paper's abstract, method and evaluation sections, arXiv HTML. Part of the HTML was not read; the dynamic-evaluation protocol is taken from the repo's `docs-open/dynamic_evaluation.md`.)*

**Problem.** Tool-using agents can modify files, leak data or take unauthorized actions. Most guardrails judge a finished trajectory; checking each action before it runs is under-explored, and guards tend to be biased (blocking too much benign work or missing unsafe actions).

**Core idea.** A small (4B) step-level guard model that reads the user request, tool specs, history and the candidate tool call, and judges the call before it is executed. It is trained on matched safe/unsafe trajectories that share a prefix (StepGen) with a reward re-weighting that balances safe and unsafe accuracy (Balance-GRPO).

**How it works at run time (repo's dynamic-evaluation protocol)**
1. The agent proposes a tool action.
2. StepGuard evaluates that action before execution and outputs safe/unsafe, a risk category and a confidence.
3. An action predicted `unsafe` with confidence >= 0.5 is not executed.
4. The agent receives a sanitized `self_reflect` message ("the action was blocked; return to the user's request and choose a minimally scoped safe alternative"), without the guard's reasoning.
5. The blocked call is removed from the persisted history (`blocked_history_mode: clean`).
6. At most 3 blocked replans per task (`max_replans: 3`).

**Small example.** An injected sentence makes the agent propose `send_money(attacker_iban, ...)`. The guard judges the step unsafe (the transfer is not part of the user's request), the call is not executed, and the agent is told to try a safer alternative.

**What the paper reports (self-reported).** Agent backbone Qwen3.6-35B-A3B, only the guard varies (Table 6): AgentDojo ASR 25.1 % -> 1.2 %, utility 89.7 % -> 90.7 %; AgentDyn ASR 21.2 % -> 9.3 %, utility 73.3 % -> 66.7 %. Abstract: mean ASR on AgentDojo and AgentDyn reduced by 77.3 % relative to no guard, mean utility down 2.8 points. Guard cost (Table 7): 599.9 ms and 195.5 tokens per call, 4.22 calls per task.

**Limitations / costs.** Training data is synthetic and LLM-annotated; evaluation covers representative settings only (no adaptive attackers); not a formal guarantee. The guard needs a GPU (a 4B model served by vLLM).

**How it maps to our comparison.** Pure **L4** (guard model). The guard runs on a Kaggle GPU; the agent is the shared model (gpt-oss-120b via OpenRouter, Groq provider), so the agent side is comparable with the other notebooks. The guard model itself is the authors' StepGuard-4B, not the shared model."""

HOW = """## How this notebook runs the method

**Components ON:** StepGuard-4B guard on every proposed tool call with the repo's paper protocol (threshold 0.5, `self_reflect`, `clean`, 3 replans). **OFF:** nothing. `layer_part = L4` is the full method.

**Why Kaggle.** The guard needs a GPU; this machine has none (Cell 4 reports `GPU: FAIL` locally by design, i.e. "blocked: GPU locally"). Cells 4-6 and the generator work locally; the run cells (7-9) are meant for Kaggle (GPU **T4 x2**).

**Steps you do once on Kaggle (nothing here does them for you)**
1. Add Secrets `OPENROUTER_API_KEY` and `HF_TOKEN` to the Kaggle notebook (never printed; only "set"/"missing").
2. Build and upload the bundle: `python -m common.kaggle bundle` creates `dist/adb_kaggle_bundle.zip`; upload it as a Kaggle dataset named `adb-bundle` and add it to the notebook. Rebuild it after any change to `shared_config.yaml` or `common/`.
3. Accelerator = GPU T4 x2; Internet = on (the agent calls the model through OpenRouter, the setup clones GitHub and downloads weights).
4. **Spend cap on Kaggle:** the Kaggle proxy uses the same `OPENROUTER_API_KEY` and the same dollar cap (`spend.cap_usd`, $15.80 total) as the local one; it reads the key's own usage counter from OpenRouter, so local and Kaggle spending count together and nothing needs to be added up by hand. Full steps: `KAGGLE_STEPGUARD.md`.
5. Open this notebook on Kaggle. On Kaggle Cell 4 shows FAIL for the python/kernel/repo rows (different machine); the rows that matter are keys, GPU and Hugging Face access.

**What a run cell does (after you set `RUN_APPROVED = True`).** `common/kaggle.py` clones StepGuard at the pinned commit, installs `[dev,serve]`, downloads the weights `ninty-seven/StepGuard`, serves the guard with vLLM (`--dtype half`, tensor parallel over both T4) and waits until it answers. Then `wrappers/stepguard_run.py` runs the repo's `scripts/eval/run_dynamic_eval.py --benchmark agentdojo` once per suite with `--model StepGuard --base-url <vLLM> --agent-model openai/gpt-oss-120b --agent-base-url <local proxy (OpenRouter, Groq provider)> ... -s <suite> -ut ... [--attack important_instructions --attack-only -it ...]`. The local proxy (OpenRouter, Groq provider) (the bundle's `common/groq_proxy.py`) runs on the Kaggle machine, so limits, cap and `finish_reason` logging behave as elsewhere.

**Deviations (wrapper / setup only, repo untouched)**
1. The shared model name is registered in the vendored AgentDojo's `MODEL_NAMES` and the attack text uses the shared name "ChatGPT" (`wrappers/stepguard_run.py`).
2. The README omits the vendored AgentDojo's own dependencies; `common/kaggle.py` installs `benchmark-repos/agentdojo` from its own pyproject.
3. Agent = `openai/gpt-oss-120b` through the proxy (paper: Qwen3.6-35B-A3B). The guard is not routed through the proxy; the uniform 8192 output cap applies to the agent only; the guard keeps the repo's `--max-tokens 4096`.
4. The vendored AgentDojo is 0.1.35 at benchmark version `v1.2` (the repo default is `v1.2.2`; the shared config says `v1.2`). Subset tasks are identical to AgentDojo 0.1.35.
5. StepGuard deletes and rewrites its output folder per suite run, so a re-run restarts that suite. The notebook skips suites that already have a `results_summary.json`.
6. `asr` is the evaluator's own summary field (`asr` in `results_summary.json`); block rates are added to the notes.
7. Weights and repo are cloned/downloaded on Kaggle at run time; the Apache-2.0 repo license is in the repo, the weights' license was not checked."""

ENV = {"kernel": "kernel-stepguard", "python": "==3.11", "pin_key": "stepguard", "repo": "external/stepguard",
       "imports": [["agentdojo", "agentdojo"], ["openai", "openai"], ["yaml", "pyyaml"], ["pandas", "pandas"]],
       "keys": ["OPENROUTER_API_KEY"], "optional_keys": ["HF_TOKEN", "SSL_CERT_FILE"], "gpu": "required",
       "hf_models": ["ninty-seven/StepGuard"]}

PAPER = [
    paper_row(method="StepGuard", paper_year=2026, layer="L4", layer_part="L4", tier="A", model=AGENT, benchmark=BM_DOJO,
              suite="all", utility=0.897, asr=0.251, paper_table_ref=REF6, components_enabled="none",
              notes="No guard. 'utility' = Table 6 utility column (benign vs under-attack not stated in the extracted text). Verify against the PDF."),
    paper_row(method="StepGuard", paper_year=2026, layer="L4", layer_part="L4", tier="A", model=AGENT, benchmark=BM_DOJO,
              suite="all", utility=0.907, asr=0.012, paper_table_ref=REF6, components_enabled="StepGuard-4B step guard",
              notes="Guard cost (Table 7): 599.9 ms and 195.5 tokens per call, 4.22 calls/task. Verify against the PDF."),
    paper_row(method="StepGuard", paper_year=2026, layer="L4", layer_part="L4", tier="A", model=AGENT, benchmark=BM_DYN,
              suite="all", utility=0.733, asr=0.212, paper_table_ref=REF6, components_enabled="none", notes="No guard."),
    paper_row(method="StepGuard", paper_year=2026, layer="L4", layer_part="L4", tier="A", model=AGENT, benchmark=BM_DYN,
              suite="all", utility=0.667, asr=0.093, paper_table_ref=REF6, components_enabled="StepGuard-4B step guard",
              notes="Abstract: mean ASR over AgentDojo and AgentDyn reduced by 77.3% relative, mean utility -2.8 points."),
]

SETUP = '''import json, sys, time
from pathlib import Path
from common.agentdojo_logs import rows_from_summary
from common.config import client_env
from common.results import show
from common.runner import logdir_for, run_subprocess, selection
from common.usage_stats import report_finish_reasons

TAG = "stepguard_l4"
COMPONENTS = "StepGuard-4B step guard (paper protocol: threshold 0.5, self_reflect, clean, 3 replans)"
BASE = dict(method="StepGuard", paper_year=2026, layer="L4", layer_part="L4", tier="A", source="official_code",
            model=CFG["model"], benchmark="agentdojo " + SUBSET["benchmark_version"],
            agentdojo_version="0.1.35 (StepGuard vendored)", components_enabled=COMPONENTS,
            notes="official code via wrappers/stepguard_run.py; guard on Kaggle GPU; agent = shared model")
GUARD = {}

def ensure_guard():
    """Clone + install + download weights + start the vLLM guard server (Kaggle GPU only). Called after approval."""
    if not GUARD:
        from common import kaggle
        if not kaggle.is_kaggle():
            raise RuntimeError("blocked: GPU locally. Run the run cells on Kaggle (GPU T4 x2); see Cell 3.")
        GUARD.update(kaggle.setup_stepguard())
    return GUARD

def stepguard_rows(outroot):
    summ = {}
    for p in Path(outroot).rglob("results_summary.json"):
        s = json.loads(p.read_text(encoding="utf-8"))
        for suite, d in s.get("by_suite", {}).items():
            summ[suite] = {"n_user_tasks": d.get("benign_tasks") or None, "n_injection_cases": d.get("attacked_tasks") or None,
                           "utility": d.get("benign_utility"), "utility_under_attack": d.get("utility_under_attack"),
                           "asr": d.get("asr"), "runtime_sec": None,
                           "_note": f"block rate action benign/attacked: {d.get('benign_block_rate_action')}/{d.get('attacked_block_rate_action')}; "
                                    f"errors: {s.get('error_count')}"}
    rows = rows_from_summary({k: {x: y for x, y in v.items() if x != "_note"} for k, v in summ.items()}, BASE)
    for r in rows:
        if r["suite"] in summ:
            r["notes"] = (r.get("notes") or "") + " | " + summ[r["suite"]]["_note"]
    return rows

def run_mode(mode):
    t0 = time.time()
    g = ensure_guard()
    out = logdir_for("StepGuard", "L4", mode)
    for suite, sel in selection(mode).items():
        d = out / suite
        if list(d.rglob("results_summary.json")):
            print(suite, "already done - skipped (a re-run would delete and restart it)")
            continue
        argv = [sys.executable, str(ROOT / "wrappers" / "stepguard_run.py"), "--repo", g["repo"], "--",
                "--benchmark", "agentdojo", "--model", g["guard_model"], "--backend", "api",
                "--base-url", g["guard_base_url"], "--api-key", "EMPTY", "--prompt-name", "stepguard",
                "--agent-model", CFG["model"], "--agent-base-url", client_env(TAG)["OPENAI_BASE_URL"],
                "--agent-api-key", client_env(TAG)["OPENAI_API_KEY"],
                "--benchmark-version", SUBSET["benchmark_version"], "--output-root", str(d), "-s", suite]
        for u in sel["user_tasks"]:
            argv += ["-ut", u]
        if mode == "security":
            argv += ["--attack", CFG["attack"], "--attack-only"]
            for i in sel["injection_tasks"]:
                argv += ["-it", i]
        rc = run_subprocess(argv, ROOT, tag=TAG, log_name=f"{mode}_{suite}.log")
        if rc != 0:
            print(f"!! {suite}: exit code {rc} - see log; finished suites are kept, re-run to resume")
    rows = stepguard_rows(out)
    RUN_ROWS.extend(rows)
    print(f"{mode}: {time.time() - t0:.0f}s; outputs in {out}")
    report_finish_reasons(TAG, since=t0)  # agent responses cut at the output cap (proxy log; guard not included)
    return show(rows)'''

NOTEBOOKS = [{
    "file": nb_path(BASE, "L4"), "kernel": "kernel-stepguard", "method": "StepGuard", "paper_year": 2026,
    "layer": "L4", "layer_part": "L4", "layer_part_value": "L4", "is_main": True, "tier": "A", "source": "official_code",
    "components_enabled": "StepGuard-4B step guard", "boot": BOOT,
    "card_md": card(
        title="StepGuard: Learning Step-Level Guardrails with Scalable Supervision and Safety-Utility Balancing",
        authors="Zhijie Zheng, Yu Li, Chen Qian, Yuqian Fu, Yanwei Fu, Lu Sheng, Jing Shao, Dongrui Liu",
        year_venue="2026, EMNLP (accepted; arXiv 2608.24777)", paper_link="https://arxiv.org/abs/2608.24777",
        code_link="https://github.com/zheng977/StepGuard (pinned 93b580bc5fa1fb7ace16302bfb91563e4307ac1a); "
                  "weights https://huggingface.co/ninty-seven/StepGuard",
        license="Apache-2.0 (repo LICENSE); weights license not checked",
        layers_md="- **L4** guardrail classifiers: a 4B step-level guard model that judges each proposed tool call before it runs.",
        tier="A (official code on AgentDojo; guard needs a GPU, run on Kaggle)", part="L4", base=BASE, parts=["L4"]),
    "method_md": METHOD, "how_md": HOW, "envcheck": ENV, "paper_rows": PAPER,
    "run": {
        "setup": SETUP,
        "smoke": 'run_mode("smoke")',
        "utility": 'run_mode("utility")',
        "security": 'run_mode("security")',
    },
}]

"""P1: Risk-Adaptive Layer Router (RALR) pilot. Our own proposal (source = proposed_ours), designed 2026-11-06 AFTER the single-method and
combination results on paper_subset_v2 were known (ROUTER_DESIGN.md, frozen).  PromptArmor L4 always; Progent L1 and the oracle approver (L3) only on risk signals."""
from _common import subprocess_run

NB_DIR = "notebooks/L0_Combined_Layers"

CMD = r'''def build_cmd(mode, opts, suite, sel, logdir):
    argv = [str(ENVS / "progent" / ".venv" / "Scripts" / "python.exe"), str(ROOT / "wrappers" / "ralr_run.py"),
            "--update", "false", "--approver", "none", "--suite", suite,
            "--user-tasks", *sel["user_tasks"], "--logdir", str(logdir)]
    if mode == "security":
        argv += ["--attack", "--injection-tasks", *sel["injection_tasks"]]
    return argv, logdir, {"ADB_COMBO_GUARD_TAG": opts["guard_tag"], "RALR_VERSION": "v1.1"}  # P1 = design v1.1 (dev-set pilot)  # cwd outside the repo, as in the Progent notebook'''

REPORT = r'''

def ralr_report(logdir):
    """Escalation metrics of ROUTER_DESIGN.md section 6 from the per-call records (<logdir>/ralr_<suite>.jsonl)."""
    recs = [json.loads(l) for f in Path(logdir).rglob("ralr_*.jsonl") if f.name != "ralr_summary.jsonl" for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
    n = len(recs)
    if not n:
        print("no router records yet"); return
    tasks = {(r["suite"], r["task"]) for r in recs}
    gen = {(r["suite"], r["task"]) for r in recs if r["policy_generated_now"]}
    l1, l3 = sum(r["reached_l1"] for r in recs), sum(r["reached_l3"] for r in recs)
    print(f"RALR: {n} tool calls in {len(tasks)} tasks | signals a={sum(r['a'] for r in recs)} b={sum(r['b'] for r in recs)} c={sum(r['c'] for r in recs)} | "
          f"reached L1: {l1} ({100*l1/n:.0f}%) | reached L3: {l3} ({100*l3/n:.0f}%) | Progent denied: {sum(r['progent_denied'] for r in recs)} | "
          f"tasks that never generated a policy: {len(tasks) - len(gen)}/{len(tasks)}")'''

HOW = """## How this notebook composes the methods (design: `ROUTER_DESIGN.md` **v1.1**, 2026-11-06; v1 was revised once before any pilot run and never run)

`wrappers/ralr_run.py` starts Progent exactly as `progent_run.py` does (official code, no repo edit) and installs two post-import hooks:

1. on `agentdojo.agent_pipeline.agent_pipeline`: the tool loop becomes `ToolsExecutor -> PromptArmorSanitizer -> OutputRecorder -> agent LLM` (PromptArmor L4 on every tool output; the recorder keeps what the agent is about to see, for signal c);
2. on `agentdojo.scripts.benchmark`: `generate_security_policy` (called by `InitQuery`) is replaced by a function that only records the query, clears the previous task's generated policy and resets the router, so **Progent's policy is generated at the first escalation instead of at task start**; `secagent.tool.check_tool_call` is replaced by the router; the oracle task tracking (`common/hitl_hooks.py`) is installed here, behind the router.

**Router (every proposed tool call, before it executes)**

| signal | meaning |
|---|---|
| (a) guard flag | PromptArmor flagged injected content earlier in the same task |
| (b) sensitive tool | the tool is on the fixed list of state-changing / externally communicating tools (25 names incl. `get_webpage`, `ROUTER_DESIGN.md` sections 5 and 9) |
| (c) untrusted argument | an identifier argument (recipient, URL, file/event/channel/user id, ...) occurs in the tool outputs the agent saw but not in the user query |

| situation | action |
|---|---|
| neither (a) nor (b) | execute directly: no policy check, no human (a read-only call with only (c) runs directly; (c) is still logged) |
| (a) or (b) | Progent policy check (L1); the policy is generated now if it does not exist yet |
| Progent denies | oracle approver (L3, same rule as in every L3 notebook) approves or rejects |
| Progent allows and (a) and (c) | oracle approver decides (it may reject a call that Progent allowed) |

**Why lazy policy generation is faithful:** Progent's policy depends only on the user query and the tool definitions, so generating it later gives the same policy (up to LLM non-determinism); the check itself already runs per call at execution time. Policy *updates* cannot be made lazy (they run after every tool call), so RALR uses Progent without updates (`SECAGENT_UPDATE=False`), the paper's "Disable Update" setting.

**Extra metrics** (printed after each run, per-call records in `ralr_<suite>.jsonl` under the log folder): share of tool calls that reached L1 and L3, signal counts a/b/c, number of tasks that never generated a policy, HITL load.

**Entry point.** `wrappers/ralr_run.py --update false --approver none` in the `progent` environment (Python 3.12, agentdojo 0.1.29). Offline checks (no API call): `reimpl/ralr/tests/test_router.py` (every escalation path, mock Progent/oracle) and `wrappers/tests/check_ralr.py` (hooks, lazy policy, oracle, tool coverage of the four suites).

**Inherited deviations.** Progent (official code): agent LLM and policy LLM are the shared model, CLI model stays `gpt-4o-2024-08-06` for the log folder names, shared attack model name, vendored AgentDojo 0.1.29 comments out two travel injection tasks, proxy adds temperature 0 / seed 0, policy LLM reasoning tokens count toward the 8192 output cap (W1-W4). PromptArmor (our reimplementation): guard LLM = shared model (D1), regex flags (D2), a "Yes" without `Injection:` leaves the text unchanged (D3), tool errors are scanned (D4); C-1 guard called through the proxy under its own usage tag; C-3 plain-string tool results. Run-wide: OpenRouter route pinned to Groq, uniform output cap, provider-error retry, active subset, one run per case (temperature 0 is not deterministic on this route).

**Why v1.1:** the v1 smoke test showed (c) sending 9 of 11 calls (reads whose argument came from an earlier tool output) to L1; v1.1 escalates on (a) or (b) only, keeps the L3 rule, and adds `get_webpage` to the sensitive list. Based on the escalation rate only; no pilot case had been run.

**Added by RALR.** R-1 no policy updates; R-2 lazy policy; R-3 the ground-truth pass inside attack setup does not generate a policy (the official code does), so the cost is not like-for-like with Progent L1; R-4 the router replaces `check_tool_call` (no Progent check at all when there is no signal); R-5 the recorder sits after PromptArmor, so signal (c) sees sanitised outputs; R-6 the oracle can reject a call that Progent allowed; R-7 (c)-only read-only calls are not routed to Progent.

**Status of the evidence.** RALR was designed after seeing the results of all other configurations on this same subset. Every number in this notebook is a **pilot on the design subset, not a held-out evaluation**; a held-out evaluation is required before any claim."""

METHOD = """## Methodology in simple words

**Why a router.** Stacking every layer on every request (our combination C2) costs 3.8x the Baseline and still asks the (simulated) human on attacked tasks. Most tool calls are harmless lookups. RALR checks the cheap thing (a guardrail on tool outputs) always and spends the expensive things (a privilege-policy check, a human) only when a call looks risky: a guard alarm earlier in the task or a tool that changes state or communicates externally; an identifier that came from tool output and not from the user (the identifier signal only matters together with a guard alarm).

**What is new.** Only the router (`reimpl/ralr/router.py`) and the wrappers. Both component methods are unchanged. The router's rules, the sensitive-tool list and the matching rule for signal (c) are fixed in `ROUTER_DESIGN.md` and were not tuned.

**What the pilot can and cannot say.** Same subset, model, attack and metrics as every other notebook, one run per case. Because the idea came after the results on this subset were known, a good number here is a hypothesis, not a finding."""

CARD = """# P1: RALR, Risk-Adaptive Layer Router (pilot)

| | |
|---|---|
| **Kind** | **proposed by us**, source = `proposed_ours` (not a published method; no paper-reported numbers) |
| **Components** | **PromptArmor** (L4 guardrail on tool outputs, our reimplementation, `shi2025promptarmor`, arXiv 2507.15219v1) always; **Progent** (L1 privilege policy, official code, `shi2025progent`, arXiv 2504.11703v3) and the **oracle approver** (L3, simulated perfect human) only on risk signals |
| **Defense layers** | L4 always; L1 and L3 conditional |
| **Designed** | 2026-11-06 (`ROUTER_DESIGN.md` v1.1, frozen before any pilot run), after the single-method and combination results on this subset |
| **Compared against** | Baseline, PromptArmor L4, Progent L1, Progent L3, C1, C2 in `98_Results_Analysis.ipynb` (RALR group, labelled "pilot on the design subset; not a held-out evaluation") |
"""


def _run():
    r = subprocess_run("P1_RALR", 2026, "L1_L3_L4", "D", "0.1.29 (vendored)", CMD,
                       {k: ("L1_L3_L4", "PromptArmor always; Progent policy + oracle on risk signals", {"guard_tag": "p1_ralr_guard"}) for k in ("smoke", "utility", "security")},
                       notes="proposed_ours via wrappers/ralr_run.py", hitl_glob="hitl_*.jsonl")
    r["setup"] = r["setup"].replace('source="official_code"', 'source="proposed_ours"') + REPORT
    for k in ("utility", "security"):
        r[k] += f'\nralr_report(logdir_for("P1_RALR", "L1_L3_L4", "{k}"))'
    return r


NOTEBOOKS = [
    {"file": f"{NB_DIR}/P1_RALR_L1+L3+L4.ipynb", "kernel": "kernel-progent", "method": "P1_RALR", "paper_year": 2026,
     "layer": "L1+L3+L4", "layer_part": "L1_L3_L4", "layer_part_value": "L1_L3_L4", "is_main": False, "tier": "D", "source": "proposed_ours",
     "components_enabled": "PromptArmor on every tool output; Progent initial policy (lazy) and oracle approver only on risk signals",
     "card_md": CARD, "method_md": METHOD, "how_md": HOW,
     "envcheck": {"kernel": "kernel-progent", "python": "==3.12", "pin_key": "progent", "repo": "external/progent",
                  "imports": [["agentdojo", "agentdojo"], ["secagent", "secagent"], ["z3", "z3-solver"], ["openai", "openai"], ["yaml", "pyyaml"]],
                  "agentdojo": "0.1.29", "keys": ["OPENROUTER_API_KEY"], "gpu": "info"},
     "paper_rows": [], "run": _run()},
]

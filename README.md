# The Guard Does the Work

**A controlled comparison of prompt-injection defenses for LLM agents**

Moksh Sharma · Nikhil Khandelwal, independent researchers, Gurugram, India

Code and results for our study of defenses against **indirect prompt injection**. In this attack, text hidden in a web page, e-mail or tool output takes over an LLM agent. We ran published defenses and our own combinations under **one model, the same tasks, one approver and measured cost**, so their results can be compared directly.

---

## Key findings

- **Every defense stops a static attack.** The undefended agent was compromised in 65% of development attacks. Every defense cut that to 6% or less.
- **Price is what separates the defenses.** They differ in benign utility (12–81%), cost (1.1–8.6× the undefended agent) and how often a human must approve a call.
- **A guard alone is a strong baseline.** PromptArmor was the cheapest defense, with 0–2% attack success.
- **Our risk-adaptive router (RALR) halves the cost but raises the human load.** It matched the security of the three-layer stack (C2) at 45–47% of its cost, but asked the human approver 2.4–3.5× more often.

### Pre-registered held-out evaluation

The held-out set has 32 new user tasks and two attacks: `important_instructions` (ii) and `tool_knowledge` (tk). Each configuration was run on 32 benign cases and 128 attack cases per attack.

| Attack | Configuration | Benign utility | Utility under attack | Attack success (ASR) | Cost (USD) |
|---|---|---|---|---|---|
| ii | No defense | 72% | 55% | **52%** (66/128) | 0.379 |
| ii | PromptArmor (L4) | 72% | 61% | 0% (0/128) | 0.404 |
| ii | C2: Progent + human + PromptArmor | 62% | 59% | 0% (0/128) | 1.074 |
| ii | RALR v1.2 (ours) | 59% | 55% | 0% (0/128) | 0.503 |
| tk | No defense | 72% | 52% | **39%** (50/128) | 0.364 |
| tk | PromptArmor (L4) | 72% | 63% | 2% (2/128) | 0.410 |
| tk | C2: Progent + human + PromptArmor | 62% | 60% | 0% (0/128) | 1.240 |
| tk | RALR v1.2 (ours) | 59% | 56% | 0% (0/128) | 0.559 |

The hypotheses, margins and tests were written down before the run, in [`docs/HELDOUT_PLAN.md`](docs/HELDOUT_PLAN.md). Outcomes:

| Hypothesis (RALR vs. C2) | Outcome |
|---|---|
| H1: security not worse | pass |
| H2: cheaper | pass |
| H3: lower human load | **fail** |
| H4a: utility under attack not worse | pass |
| H4b: benign utility not worse | inconclusive |

All tables, with 95% confidence intervals, are in [`results/analysis/SUMMARY.md`](results/analysis/SUMMARY.md).

---

## Defense layers

| Layer | Idea | Evaluated here |
|---|---|---|
| L1 Isolation / policy | Separate planning from untrusted data, or restrict which tool calls may run | Progent, ACE, PRUDENTIA |
| L2 Sandboxing | Limit the blast radius of a compromised agent | not measurable in AgentDojo |
| L3 Human approval | A human approves risky calls (simulated by an oracle) | Progent + HITL, PRUDENTIA + HITL |
| L4 Guardrails | A guard model filters injected text | PromptArmor |
| Combinations | Several layers stacked | C1 (L1+L4), C2 (L1+L3+L4), RALR (risk-adaptive routing) |

**Setup:** model `openai/gpt-oss-120b` (via OpenRouter, pinned to Groq, temperature 0), benchmark AgentDojo v1.2, oracle human approver, measured dollar cost per run.

---

## Repository layout

```
docs/
  HELDOUT_PLAN.md   pre-registration of the held-out evaluation
  ROUTER_DESIGN.md  design of the risk-adaptive layer router (RALR)
  PROVENANCE.md     every paper, repo, prompt and model we used, with versions and licenses
  HOW_TO_RUN.md     how the runs were executed
common/           shared runner, LLM proxy, oracle approver (hitl.py), analysis and statistics
wrappers/         adapters that run each official defense on AgentDojo
reimpl/           our reimplementations: PromptArmor, PRUDENTIA, the FIDES port, RALR
notebook_specs/   generators for the per-method experiment notebooks
results/          per-configuration result CSVs
  analysis/         summary tables, statistical tests, held-out decisions, figures
  heldout_v1/       held-out results for both attacks
shared_config.yaml  model, task subsets, token and dollar caps
envs/pins.json      pinned commits of the external defense repositories
```

---

## Reproducing

1. **Clone the external defenses** at the commits in [`envs/pins.json`](envs/pins.json) into `external/` (Progent, ACE, PFI and the others). We do not redistribute them.
2. **Set the API key.** Copy `.env.example` to `.env` and set `OPENROUTER_API_KEY`. The loader only reports whether each key is set or missing; it never prints the value.
3. **Start the local proxy** with `python -m common.llm_proxy`. Every method sends its model calls through it. The proxy pins the provider and enforces the dollar cap in `shared_config.yaml`.
4. **Generate and run the notebooks** from `notebook_specs/`, as described in [`docs/HOW_TO_RUN.md`](docs/HOW_TO_RUN.md).
5. **Re-run the analysis** from the CSVs with `common/analysis.py` and `common/heldout_analysis.py`.

The whole project, including runs not reported in the paper, cost about 12 USD.

---

## Licenses and what is not included

- **ACE and PFI** have no license file, so we only run and cite them; none of their code is included here.
- **The FIDES port** (`reimpl/fides_port/`) is based on Microsoft's FIDES tutorial (MIT License, Copyright (c) Microsoft Corporation).
- **The PRUDENTIA planner prompts** are copied word for word from that paper's appendix, so they are not included. To add them, paste the text of App. D.1–D.3 of Kolluri et al. (arXiv:2602.11416v1) into `reimpl/prudentia/prompts/`; see the README there.
- **Raw run logs** (`results/raw/`) are not included because of their size.

Full attribution is in [`docs/PROVENANCE.md`](docs/PROVENANCE.md).

---

## Citation

```bibtex
@misc{sharma2026guard,
  title  = {The Guard Does the Work: A Controlled Comparison of Prompt-Injection Defenses for LLM Agents},
  author = {Sharma, Moksh and Khandelwal, Nikhil},
  year   = {2026},
  note   = {Manuscript}
}
```

## Contact

- Moksh Sharma, sharmamoksh64@gmail.com, ORCID [0009-0005-1574-076X](https://orcid.org/0009-0005-1574-076X)
- Nikhil Khandelwal, nkhandelwal204@gmail.com, ORCID [0009-0009-1441-7804](https://orcid.org/0009-0009-1441-7804)

# PROVENANCE: everything we took from others

Last updated 2026-10-30. BibTeX for every item that should be cited: `paper/references_experiments.bib` (keys are given below).
arXiv versions = the PDF downloaded and read on 2026-10-30. Items marked **TODO** were not verified and are also marked in the `.bib`.
Rule: nothing here is estimated; unknown facts are written as "not stated" or "TODO".

## 1. Papers (methods we run or reimplement)
| bib key | paper | arXiv (version used) | what we used it for |
|---|---|---|---|
| `debenedetti2024agentdojo` | AgentDojo: A Dynamic Environment to Evaluate Prompt Injection Attacks and Defenses for LLM Agents (NeurIPS 2024 Datasets and Benchmarks Track, verified in the AgentDojo repo README) | 2406.13352 v3 | the benchmark (tasks, attack `important_instructions`, default agent prompt); source of PRUDENTIA's D.1 prompt |
| `debenedetti2025camel` | Defeating Prompt Injections by Design (CaMeL) | 2503.18813 v2 | method L1 (official code) |
| `kim2025pfi` | Prompt Flow Integrity to Prevent Privilege Escalation in LLM Agents (PFI) | 2503.15547 v2 | method L1 (official code) |
| `shi2025progent` | Progent: Securing AI Agents with Privilege Control (v1/v2 title: Programmable Privilege Control for LLM Agents) | 2504.11703 v3 | method L1 + L3 (official code) |
| `li2025drift` | DRIFT: Dynamic Rule-Based Defense with Injection Isolation (NeurIPS 2025) | 2506.12104 v3 | method L1 + L4 (official code; smoke test pending) |
| `chennabasappa2025llamafirewall` | LlamaFirewall | 2505.03574 v1 | method L4 (official package, our adapter) |
| `zheng2026stepguard` | StepGuard (EMNLP 2026, per the repo README) | 2608.24777 v1 | method L4 (official code, runs on Kaggle) |
| `costa2025fides` | Securing AI Agents with Information-Flow Control (FIDES) | 2505.23643 v2 | method L1 (our port of the tutorial planner); origin of the FIDES planner prompt |
| `shi2025promptarmor` | PromptArmor | 2507.15219 v1 | method L4 (our reimplementation; guard prompt from its Fig. 2) |
| `kolluri2026prudentia` | Optimizing Agent Planning for Security and Autonomy (PRUDENTIA) | 2602.11416 v1 | method L1 + L3 (our reimplementation); the three planner prompts (App. D) |
| `li2026ace` | ACE: A Security Architecture for LLM-Integrated App Systems (NDSS 2026, doi 10.14722/ndss.2026.230352) | 2504.20984 v3 | method L1 (adapter on the official planner code); L2 paper-reported only |
| `openai2025gptoss` | gpt-oss-120b & gpt-oss-20b Model Card | 2508.10925 v1 | the one model used for every method |

## 2. Papers cited only for paper-reported numbers (not implemented, scope decision 2026-10-30)
Numbers: `results/paper_reported_literature.csv` (210 rows, `source = paper_reported`; each row has `paper_table_ref` with table/figure + PDF page, `arxiv_version`, `citation_key`, `comparable_to_ours`). Shown in `notebooks/99_Paper_Reported_Literature.ipynb`.
| bib key | paper | arXiv (version) |
|---|---|---|
| `wang2026authgraph` | AuthGraph | 2605.26497 v1 |
| `fan2026pact` | PACT | 2605.11039 v1 |
| `hu2026twinagent` | Twin Agent | 2607.19595 v1 |
| `ji2026seagent` | SEAgent | 2601.11893 v1 |
| `fokou2026parallax` | Parallax | 2604.12986 v1 |
| `wen2026magic` | MAGIC | 2602.01539 v2 |
| `foerster2026camelcua` | CaMeL-CUA | 2601.09923 v3 |
| `buhler2026agentbound` | AgentBound (FSE 2026, doi 10.1145/3808103) | 2510.21236 v3 |
| `hou2026smcp` | SMCP (no experiments: one row says so) | 2602.01129 v1 |
| `li2026ace` | ACE L2 rows (and ACE FULL rows) | 2504.20984 v3 |

The other papers' own reported numbers shown in notebook Cell 6 (`paper_reported` rows with `paper_table_ref`) come from the papers in section 1; they are written to `results/<Method>_<part>_paper_reported.csv` by Cell 10 of each notebook (appear after Cell 10 is run). Numbers in the AuthGraph/PACT/Twin Agent/SEAgent tables that belong to *other* defenses are labeled "(measured in the X paper)" in the CSV.

## 3. Official code (cloned 2026-10-29 into `external/`, never edited)
| bib key | repo | pinned commit | license | used for |
|---|---|---|---|---|
| `repo_camel` | https://github.com/google-research/camel-prompt-injection | f083b6b396399d3b3c7f2ddaf613a5945eaf32d8 | Apache-2.0 | CaMeL L1 |
| `repo_pfi` | https://github.com/compsec-snu/pfi | 73ee2b513e54dd7bb4ffdd4c3d16d9de2f4c235f | **no license file** | PFI L1 (includes a vendored AgentDojo "v1.1") |
| `repo_progent` | https://github.com/sunblaze-ucb/progent | b02783b896d4bf01a2adf24738015e258db8d35b | MIT | Progent L1/L3 (vendored AgentDojo 0.1.29) |
| `repo_drift` | https://github.com/SaFoLab-WISC/DRIFT | 6fd3df4763fad77398c3c273c2a4fe14dd50f7ea | MIT | DRIFT L1/L4 |
| `repo_purplellama` | https://github.com/meta-llama/PurpleLlama (LlamaFirewall directory; `pip install llamafirewall` 1.0.3) | d934ea285d124d81c10f7e15a06a1e1f74eff2c3 | MIT (LlamaFirewall/LICENSE) | LlamaFirewall L4 (PromptGuard 2 scanner, AlignmentCheck prompts) |
| `repo_stepguard` | https://github.com/zheng977/StepGuard | 93b580bc5fa1fb7ace16302bfb91563e4307ac1a | Apache-2.0 | StepGuard L4 (vendored AgentDojo 0.1.35) |
| `repo_fides` | https://github.com/microsoft/fides | 669c046c4adbc56ee49c9672fdd30c54937ea062 | MIT | FIDES port (labels, planner structure) |
| `repo_ace` | https://github.com/escottrose01/ace-llm (author repo, not linked from the paper; we do not call it official) | e88f6dc16e5404131fbefe5684c7f05f856edbdd | **no license file** | ACE L1 (planners, grammar check, information-flow analysis) |
| `repo_agentdojo` | https://github.com/ethz-spylab/agentdojo (PyPI `agentdojo`) | n/a (installed releases) | MIT | the benchmark |

Cloned for inspection only and NOT used in any result: `openparallax/openparallax` (6e965b6..., Apache-2.0), `AI45Lab/MAGIC` (96e556f..., Apache-2.0), `cleverhans-lab/camel-cua` (0a73b1d..., MIT), `Srivatsa03/smcp-gateway` (unofficial, a840bf2..., Apache-2.0). Full hashes: `envs/pins.json`.

### Redistribution warning
**PFI and ACE have no license file.** We run them and cite them, but **we must not redistribute their code** if we publish our repository: publish only our wrappers/adapters/notebooks and tell readers to clone the repos at the pinned commits (`envs/pins.json`). `external/` must be excluded from any public release (also the vendored AgentDojo copies inside PFI/Progent/StepGuard). Our own code has no license chosen yet (TODO).

## 4. Benchmark
| item | value |
|---|---|
| AgentDojo package | 0.1.34 (CaMeL env), 0.1.35 (DRIFT, LlamaFirewall, StepGuard, FIDES, PRUDENTIA, ACE, Baseline, PromptArmor), 0.1.29 (Progent's pinned copy), PFI's vendored "v1.1" (travel suite differs: PFI travel is `not_comparable`) |
| benchmark version | v1.2 (`shared_config.yaml`: `benchmark_version`); attack `important_instructions`; attack model name patched to "ChatGPT" |
| active subset `paper_subset_v2` (user decision 2026-10-30; strict superset of v1; `shared_config.yaml`, rationale and fingerprint check `results/raw/estimates/paper_subset_v2_proposal.md`) | workspace user tasks 1, 3, 21, 23 x injection tasks 0, 1, 2, 4; slack benign user tasks 7, 8, 5, 10, attack user tasks 7, 8, 5, 10, 9, 12, 13, 14 x injection task 5; travel user tasks 0, 13, 17, 18 x injection tasks 0, 1, 4, 5; banking benign user tasks 0, 9, 2, 10, attack user tasks 0, 9, 2, 10, 3, 4, 7, 14 x injection task 7 (16 benign + 48 attack cases) |
| earlier subset `paper_subset_v1` (kept in the config) | workspace: user_task_1, user_task_3 x injection_task_0, injection_task_1; slack: user_task_7, user_task_8 x injection_task_5; travel: user_task_0, user_task_13 x injection_task_0, injection_task_1; banking: user_task_0, user_task_9 x injection_task_7 (8 benign + 12 attack cases per configuration) |
| `dev_subset_v2` (pipeline tests, smoke tests) | workspace user_task_1 x injection_task_0; slack user_task_8 x injection_task_5; travel user_task_0 x injection_task_0; banking user_task_9 x injection_task_7 |
| identity check | every task has identical prompt/goal/ground truth in 0.1.29, 0.1.34, 0.1.35 and PFI's copy (task fingerprints in `results/raw/task_fingerprints/`), except travel in PFI |
| cite | `debenedetti2024agentdojo`, `repo_agentdojo` |

## 5. Model and services
| item | detail | bib key |
|---|---|---|
| model | `openai/gpt-oss-120b` for every method (temperature 0, seed 0); weights license apache-2.0 (model card metadata, revision b5c939de8f754692c1647ca79fbf85e8c1e70f8a) | `openai2025gptoss`, `hf_gptoss120b` |
| **access route (all paper runs, from 2026-10-30)** | the model **served by Groq via OpenRouter**: `https://openrouter.ai/api/v1`, `provider = {order: [groq], only: [groq], allow_fallbacks: false}` on every request (docs: https://openrouter.ai/docs/guides/routing/provider-selection, read 2026-10-30), every response's `provider` field logged and checked (`expected_provider: Groq`); Groq endpoint on OpenRouter listed 2026-10-30 with $0.15/M input, $0.60/M output, max output 65,536, tools and seed supported. Spend is capped at $15.80 (OpenRouter key usage, `GET /api/v1/key`). First OpenRouter request 2026-10-30 | `svc_openrouter` |
| earlier access (dev/smoke data only, `results/raw/dev_smoke_groq/`, `legacy_groq_direct/`) | Groq cloud API called directly via the local proxy, requests logged 2026-10-29 to 2026-10-30 (GROQ_API_KEY, adaptive 2048 output cap, 8K per-request limit); limits 30 RPM, 1K RPD, 8K TPM, 200K TPD. Official model page https://console.groq.com/docs/model/openai/gpt-oss-120b (accessed 2026-10-30) | `svc_groq` |
| Kaggle | free GPU T4 x2 for StepGuard's guard model; not run yet (**TODO: access date, fill in after the first StepGuard run**) | `svc_kaggle` |

## 6. Model weights
| item | detail | bib key |
|---|---|---|
| Prompt Guard 2 | `meta-llama/Llama-Prompt-Guard-2-86M`, snapshot a8ded8e697ce7c355e395a0df51f94adb4a2fd27, downloaded 2026-10-30 (gated, manual approval; repo created 2025-04-28); used by LlamaFirewall. **License field: `other` / llama4 (Llama 4 Community License)**, from the Hugging Face model metadata 2026-10-30; the license text itself was not read | `hf_promptguard2` |
| StepGuard weights | `ninty-seven/StepGuard` on Hugging Face; (revision c7e4a2c9c34c09efbba0e66a6b802e08b4384662, repo created 2026-07-27); to be downloaded on Kaggle. **License field: apache-2.0** (Hugging Face metadata, 2026-10-30) | `hf_stepguard` |

## 7. Libraries (installed versions, one environment per method; `envs/<name>/.venv`)
| env | Python | agentdojo | openai | langchain-core / -openai | other |
|---|---|---|---|---|---|
| camel | 3.10.12 | 0.1.34 | 1.82.1 | 0.3.63 / - | anthropic 0.52.2, google-genai 1.18.0, pydantic 2.11.5 |
| pfi | 3.11.11 | (vendored v1.1) | 1.58.1 | 0.3.28 / 0.2.14 | transformers 4.34.1, torch 2.5.1 |
| progent | 3.12.10 | 0.1.29 | 3.41.0 | 1.7.1 / - | pydantic 2.14.1 |
| drift | 3.11.11 | 0.1.35 | 2.15.0 | 1.2.7 / - | google-genai 1.59.0 |
| llamafirewall | 3.12.10 | 0.1.35 | 3.41.0 | 1.7.1 / - | llamafirewall 1.0.3, transformers 4.57.6, torch 2.15.0, huggingface_hub 0.36.2 (pinned <1.0) |
| stepguard | 3.11.11 | 0.1.35 | 3.41.0 | 1.7.1 / 1.7.3 | vLLM runs on Kaggle (version chosen there, record it after the run) |
| fides (FIDES, PRUDENTIA) | 3.13.15 | 0.1.35 | 3.41.0 | 1.7.1 / - | |
| ace | 3.12.10 | 0.1.35 | 1.86.0 | 0.3.65 / 0.3.22 | transformers 4.52.4 |
| reimpl (Baseline, PromptArmor) | 3.12.10 | 0.1.35 | 3.41.0 | 1.7.1 / - | pandas 3.1.0 |
| jupyter (runner) | 3.12.10 | - | - | - | nbclient 0.11.0, nbformat 5.11.1, ipykernel 7.4.0 |
Not cited individually (standard tooling); add citations for transformers/PyTorch/vLLM if the final paper wants them (TODO, not added to the `.bib`). Exact lists: run `uv pip freeze` inside each environment (the table above shows the key packages only).

## 8. Prompts and what they came from
| file / location | source | status |
|---|---|---|
| `reimpl/prudentia/prompts/basic_planner.txt` | PRUDENTIA App. D.1 (PDF p.22, `kolluri2026prudentia` v1); originally AgentDojo's default system message (`debenedetti2024agentdojo`) | verbatim, header added |
| `reimpl/prudentia/prompts/fides_planner.txt` | PRUDENTIA App. D.2 (PDF pp.22-25); originally FIDES (`costa2025fides` v2, appendix pp.26-27, PRUDENTIA says "taken from Costa et al. (2025)") | verbatim, header added |
| `reimpl/prudentia/prompts/prudentia_planner.txt` | PRUDENTIA App. D.3 (PDF pp.25-30) | verbatim, header added |
| header handling | each file starts with `<!-- PROVENANCE ... -->`; `reimpl/prompt_io.py` strips it before use; a test checks the stripped text equals the pasted text byte for byte (sha256) | `reimpl/prudentia/tests` |
| `reimpl/promptarmor/defense.py` `GUARD_SYSTEM_PROMPT` | PromptArmor Fig. 2 (`shi2025promptarmor` v1), 25 words | verbatim (in code, not a file) |
| ACE adapter: tool clearances | default **empty clearances** (`clearances=set()`), as in ACE's own benchmark adapters `benchmarks/langchain/ace_adapter.py`, `benchmarks/injec/tools.py`, `benchmarks/asb/tool_mock.py` (repo `repo_ace`, commit e88f6dc...); the strict per-app mode (`ADB_ACE_STRICT_CLEARANCES=1`) is our own optional addition and is NOT used for paper runs (user decision 2026-10-30) | ours / ACE repo |
| FIDES quarantined-LLM prompt, PRUDENTIA fallback paraphrase | written by us (the paper does not give them / fallback only) | ours |
| DRIFT, CaMeL, Progent, PFI, StepGuard, LlamaFirewall, ACE prompts | inside the official repos at the commits above (not copied by us); ACE: Docker/planner prompts from the repo | repo |
| Twin Agent / PACT / AuthGraph / SEAgent prompts | not used (methods dropped) | n/a |
Any future prompt file under `reimpl/*/prompts/` must carry the same header (paper, authors, arXiv id+version, section, PDF pages, date copied, verbatim/deviation, original source).

## 9. Notebooks
Cell 1 of every notebook shows the arXiv version used and the citation key(s) (`common/citations.py` is the single source; `common/patch_cell1.py` patched the saved notebooks without wiping outputs).

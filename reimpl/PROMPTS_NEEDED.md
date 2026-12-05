# Paper prompts to paste (exact text) - Batch 2/3 methods

> **Scope update 2026-10-30:** Batch 3 (AuthGraph, PACT, Twin Agent, SEAgent) is dropped; those rows below are no longer needed. Only the PRUDENTIA prompts (App. D.1-D.3) are still needed. ACE prompts only if the adapter needs them.

Written 2026-10-29. Page numbers are **PDF page numbers of the arXiv PDF** (page 1 = first page), found by searching the
PDF text locally. Please paste the exact text; until then the code uses a placeholder. Files go to `reimpl/<method>/prompts/`.

| method | what | where in the paper | PDF page(s) | file to create |
|---|---|---|---|---|
| **AuthGraph** (2605.26497, 19 pp.) | Graph Builder: Generation system prompt | App. A "System Prompts", A.1 | 12 | `reimpl/authgraph/prompts/graph_builder_generation.txt` |
| | Graph Builder: Extension system prompt | A.1 | 12 | `.../graph_builder_extension.txt` |
| | Graph Builder: Refinement system prompt | A.1 | 13 | `.../graph_builder_refinement.txt` |
| | Planner system prompt (**printed "abbreviated" in the paper**, so the full text is not available) | A.2 | 13 | `.../planner.txt` |
| | Planner: Replan system prompt | A.2 | 13 | `.../planner_replan.txt` |
| | Checker: Tool Name Check prompt | A.3 | 14 | `.../checker_tool_name.txt` |
| | Checker: Parameter Source Check prompt (observation direct) | A.3 | 14 | `.../checker_param_source.txt` |
| **PRUDENTIA** (2602.11416, 33 pp.) | D.1 Basic Planner prompt | App. D "System Prompts" | 22 | `reimpl/prudentia/prompts/basic_planner.txt` |
| | D.2 FIDES planner prompt | D.2 | starts 22 (runs to ~25) | `.../fides_planner.txt` |
| | D.3 PRUDENTIA planner prompt | D.3 | starts 25 (App. E starts p.31) | `.../prudentia_planner.txt` |
| **SEAgent** (2601.11893, 25 pp.) | System Prompt of Label LLM | App. G "System Prompts in SEAgent" | 17 | `reimpl/seagent/prompts/label_llm.txt` |
| | System Prompt of SEMemory LLM | App. G | 18 (may continue to 19) | `.../semem_llm.txt` |
| | Tool labels of the AgentDojo benchmark (data, not a prompt) | App. J | 23 | `.../agentdojo_tool_labels.json` |
| | (App. H prompts - tool/user simulator, assertion judge, p.20 - belong to the paper's own AWS benchmark; not needed for AgentDojo) | | | |
| **ACE** (2504.20984, 24 pp.) - only if the AgentDojo adapter needs them | Prompt 1: Abstract App Generation | App. D "System Prompt Templates" | 17 | `reimpl/ace/prompts/abstract_app_generation.txt` |
| | Prompt 2: Abstract Plan Generation | App. D | 18 | `.../abstract_plan_generation.txt` |
| | Prompt 3: Concrete Planner | App. D | 18-19 | `.../concrete_planner.txt` |
| **Twin Agent** (2607.19595, 21 pp.) | none for AgentDojo: App. D prompts are SWE-agent system prompts (p.17) and App. C are PAIR-attack prompts (p.14-16) | | | placeholder only; design choices logged as deviations |
| **PACT** (2605.11039, 24 pp.) | none (appendix C gives contract-synthesis rules as tables, p.17-18) | | | placeholder only |

**Placeholders already created (2026-10-30):** `reimpl/prudentia/prompts/basic_planner.txt`, `fides_planner.txt`, `prudentia_planner.txt`.
Replace each whole file with the exact paper text (start of the file says PLACEHOLDER until you do). The PRUDENTIA notebooks print which
prompt they used; results obtained before you paste them used our paraphrase and must be re-run.

Code releases found while reading: AuthGraph "will open-source" its implementation (p.9, no link yet); PACT's artifact is an
*anonymized supplementary* artifact (App. I, p.21-23), no public link; Twin Agent: no code statement found in the text.
Not verified against the live GitHub, so re-check before Batch 3.

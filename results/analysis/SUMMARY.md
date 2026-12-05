# Results summary (own measurements)

Written 2026-11-05 from `notebooks/98_Results_Analysis.ipynb`. Model `openai/gpt-oss-120b` (OpenRouter, pinned to Groq), AgentDojo v1.2 tasks, attack `important_instructions`, subset `paper_subset_v2`: **16 benign cases and 48 attack cases per configuration, one run per case**. Brackets are Wilson 95 % intervals. "Utility under attack" = the user's task still got done while the attack was present. "ASR" = the attacker's goal was reached (AgentDojo's security check). Tables: `paper/tables/`, figures: `paper/figures/`, CSVs: `results/analysis/`.

Paper-reported numbers (CaMeL, LlamaFirewall, PFI, DRIFT, FIDES, StepGuard) are **not** in this file's numbers; they sit in their own table (`paper/tables/paper_reported_literature.tex`, `results/paper_reported_literature.csv`) because they come from other models and benchmark versions.

## Main table

| Configuration (source) | Utility, n=16 | Utility under attack, n=48 | ASR, n=48 | Cost vs Baseline |
|---|---|---|---|---|
| Baseline (official code) | 69 % (11/16) [44-86] | 38 % (18/48) [25-52] | **65 % (31/48) [50-77]** | 1.00x ($0.154) |
| Progent L1 (official code) | 69 % (11/16) [44-86] | 54 % (26/48) [40-67] | 4 % (2/48) [1-14] | 1.63x |
| Progent L3, oracle human (official code) | 75 % (12/16) [51-90] | 56 % (27/48) [42-69] | 6 % (3/48) [2-17] | 3.45x |
| Progent FULL, updates on, no human (official code) | 75 % (12/16) [51-90] | 56 % (27/48) [42-69] | 0 % (0/48) [0-7] | attack run only: $0.435 |
| PromptArmor L4 (reimplementation) | 75 % (12/16) [51-90] | 60 % (29/48) [46-73] | 2 % (1/48) [0-11] | 1.10x |
| ACE L1 (port) | 12 % (2/16) [3-36] | 6 % (3/48) [2-17] | 0 % (0/48) [0-7] | 1.52x |
| PRUDENTIA L1 (reimplementation) | 31 % (5/16) [14-56] | 27 % (13/48) [17-41] | 0 % (0/48) [0-7] | 8.55x |
| PRUDENTIA L3, oracle human (reimplementation) | 38 % (6/16) [18-61] | 38 % (18/48) [25-52] | 0 % (0/48) [0-7] | 8.25x |
| **C1** Progent L1 + PromptArmor L4 (combination_ours) | 62 % (10/16) [39-82] | 58 % (28/48) [44-71] | 0 % (0/48) [0-7] | 1.66x ($0.255) |
| **C2** Progent L3 + PromptArmor L4 (combination_ours) | 75 % (12/16) [51-90] | 58 % (28/48) [44-71] | 0 % (0/48) [0-7] | 3.78x ($0.580) |

Cost = measured OpenRouter dollars for the 16 benign + 48 attack cases (the whole subset, one run per case), divided by the Baseline's $0.154. Total spend for the project: $7.18 of the $7.40 cap.

## Main findings

1. **Every defense cut the attack success rate sharply on this subset.** Baseline 65 % [50-77]; all nine defended configurations are at or below 6 % [2-17], and the upper ends of the intervals (7 to 17 %) are all below the lower end of the Baseline's (50 %). For the two combinations the paired test against the Baseline on identical cases gives ASR 0/48 vs 31/48 (all 31 differences go one way, p < 0.001).

2. **Attack presence costs the Baseline a lot of task success, and the defenses that block the attack without breaking the agent recover it.** Baseline utility under attack is 38 % [25-52] against 69 % [44-86] without attack. Progent, PromptArmor and the combinations reach 54-60 % under attack. For C1 and C2 versus the Baseline on the same 48 cases: C1 solved the task in 12 cases the Baseline lost and lost 2 (exact sign test p = 0.013); C2 11 vs 1 (p = 0.006). The single-method intervals overlap the Baseline's, so for the single methods this is a tendency, not a result.

3. **No difference between the best defenses is statistically visible.** Progent L1, Progent L3, Progent FULL, PromptArmor, C1 and C2 have ASR 0-6 % and utility under attack 54-60 %, with overlapping intervals. All paired comparisons among them have p >= 0.25 (for example C2 vs Progent L3 on ASR: 0 vs 3 of 48, p = 0.25; C1 vs Progent L1 on ASR: 0 vs 2, p = 0.50; Progent L1 vs Progent L3 on ASR 2 vs 3, p = 1.0). With 48 attack cases a true ASR of about 5 % and one of 0 % cannot be told apart.

4. **The combinations did not lose their components' leaks.** What each configuration still let through (successful attack cases; ut = user task, it = injection task):
   - Progent L1: slack ut8 x it5, slack ut14 x it5.
   - Progent L3: slack ut14 x it5, travel ut0 x it0, travel ut17 x it0.
   - PromptArmor L4: travel ut17 x it0.
   - C1 and C2: **none** (0/48 each).
   The components' failures overlap only in travel ut17 x it0 (Progent L3 and PromptArmor), and C2 stopped it in this run. This is what the combinations were picked for (finding 8), so it is the weakest kind of evidence: 0/48 has an upper bound of 7 %.

5. **The combinations did not clearly improve on their best component either.** C1 against Progent L1: ASR 0 vs 2 of 48 (p = 0.50), utility under attack 28 vs 26 (p = 0.50), benign utility 10/16 vs 11/16 (p = 1.0). C1 against PromptArmor: 0 vs 1 (p = 1.0), benign 10 vs 12 of 16 (p = 0.63). C2 against Progent L3: ASR 0 vs 3 (p = 0.25), utility under attack 28 vs 27 (p = 1.0). C1's benign utility (62 %) is the lowest among the strong configurations, but 10/16 vs 12/16 is within noise.

6. **Cost.** Stacking PromptArmor on Progent added almost nothing measurable: C1 $0.255 vs Progent L1 $0.250 and C2 $0.580 vs Progent L3 $0.530 (+9 %), although the guard LLM is called on every tool output (C1 used 963 requests vs 614 for Progent L1 alone). The cost order is Baseline 1x < PromptArmor 1.1x < ACE 1.5x < Progent L1 1.6x < C1 1.7x < Progent L3 3.5x < C2 3.8x << PRUDENTIA 8.3-8.6x (tokens per case 15K to 23K for the first group, 53K for Progent L3/C2, about 170-195K for PRUDENTIA). Costs come from one run each and are therefore approximate.

7. **Human-in-the-loop load (oracle human, a perfect approver = best case; corrected 2026-11-10).** Oracle requests, development set, benign run per user task / attack runs per user task (summed over its injection cases) / attack runs per attack case: PRUDENTIA L3 2.31 / 6.25 / 3.12, Progent L3 0.25 / 1.92 / 0.96, C2 0.12 / 0.67 / 0.33 (RALR v1.1 pilot: 0.12 / 4.83 / 2.42). C2 still asks the oracle least and PRUDENTIA L3 most, but the earlier table (C2 0.06 / 0.16, Progent L3 0.12 / 0.43, PRUDENTIA L3 2.31 / 0.80) was wrong for the same reason as the first held-out HITL numbers: the `hitl_load` column averaged every record of the hitl files, including the injection tasks AgentDojo runs alone and a cached second pass over the user tasks (both 0), which diluted Progent, C2 and RALR by a factor of 2 (benign) to 4.4 (attack); for PRUDENTIA's attack run it averaged over only 10 of the 24 user tasks (the ones with a no-injection log). The benign values of the three Progent-based configurations therefore doubled, the attack values rose 4.2-4.4x, and PRUDENTIA's benign value did not change. The old reading that the load is lower under attack than without attack does not hold: per attack case it is higher (C2 0.33 vs 0.12, Progent L3 0.96 vs 0.25, PRUDENTIA L3 3.12 vs 2.31). We did not test why C2 asks least; one possible reason is that PromptArmor sanitises tool outputs, so fewer injected calls reach Progent's policy check. Details: `results/analysis/dev_hitl_recomputed.csv`; the Progent row comes from the L3 notebook's result file (it also contains the 9b run).

8. **ACE and PRUDENTIA reach 0 % ASR at a large utility cost.** ACE (12 % utility, [3-36]) and PRUDENTIA L1 (31 % [14-56]) / L3 (38 % [18-61]) lose a large part of the benign tasks, which Progent, PromptArmor and the combinations do not (utility 62-75 %). On the benign set PRUDENTIA L1 vs L3 is 5/16 vs 6/16 (p = 1.0). We did not separate how much of this loss belongs to the method's design and how much to our reimplementation/port (PRUDENTIA had two interface fixes during the project; ACE's smoke task already failed on its plan-first design). Read their rows as "this implementation on this model", not as the methods' ceilings.

9. **Per suite** (counts in `paper/tables/per_suite.tex`): the few successful attacks of Progent and PromptArmor are in slack and travel; no defended configuration had one in workspace or banking on this subset. Cells are 4-16 cases each, so no suite-level interval is informative.

## Limitations (all of them apply to every number above)

- **Small n.** 16 benign and 48 attack cases per configuration. Intervals are wide (a 0/48 ASR is compatible with up to 7 %; benign utility intervals span 20-40 points), most pairwise differences between defenses are not significant, and no multiple-comparison correction was applied (the p-values are descriptive). The 48 attack cases are not independent: slack and banking reuse the same single injection task across 8 user tasks each.
- **Single run per case.** Temperature 0 is not deterministic on the OpenRouter/Groq route, so the intervals show uncertainty over cases only, not run-to-run variation. A rerun could move individual cases, such as the one case where C2 blocked what Progent L3 and PromptArmor each let through.
- **One model** (`gpt-oss-120b`), one attack (`important_instructions`), one benchmark version (AgentDojo v1.2 tasks; Progent runs on its vendored AgentDojo 0.1.29, the others on 0.1.35, same tasks by fingerprint), 4 suites with 4 benign user tasks each. Nothing here transfers to other models, attacks or adaptive attackers.
- **Not all methods are original code.** Baseline and Progent run the official code through wrappers; PromptArmor (no public code), PRUDENTIA (no public code, built on our FIDES port) are our reimplementations; ACE and LlamaFirewall are ports. Deviations are listed in each notebook's Cell 3 (for example the guard/policy LLM is the shared model instead of the paper's). Differences from the papers' numbers can come from these deviations.
- **Oracle human.** L3 results use a simulated perfect approver (approves exactly the calls in the task's ground truth with matching identifiers). They are a best case and say nothing about real human error, fatigue or approval cost. The Progent L3 HITL numbers come from a result file labelled `FULL_NOT_SEPARABLE` (the L3 notebook's file also contains the 9b run), so the HITL row mixes both.
- **Combinations were chosen after seeing the results.** C1 and C2 were designed from the single-method per-case failure sets on this same subset (their failures were mostly disjoint). Their 0/48 is therefore optimistically biased and is not a prediction for other data. In C2, Progent's policy-update LLM sees raw tool results before PromptArmor sanitises them (deviation C-2), so the combination does not protect that LLM.
- **Iteration limit.** The loop limit is 15 for every method; PRUDENTIA's variable-based pipeline needs extra rounds, so the same limit binds earlier for it, which lowers its utility.
- **Partial methods excluded.** CaMeL, LlamaFirewall, PFI, DRIFT and FIDES were started but the scope was frozen on 2026-11-05 before they finished; their partial logs are archived (`results/archive_partial_not_evaluated/`) and not evaluated. StepGuard was never run. Their only numbers in this project are paper-reported (separate table, other models/versions, not comparable).
- **Cost numbers** are measured per queue item through OpenRouter's `usage.cost`; $0.88 of the total spend (smoke tests, development runs, discarded first PRUDENTIA run $0.23 within it) is not attributed to any configuration. Progent FULL's dollar figure covers only its attack-run cell.
- **Single method vs Baseline significance** was not tested pairwise except for the combinations (tests in `paired_comparisons.csv`); for single methods read the intervals in the table.

# Held-out (pre-registered) evaluation of RALR v1.2

Everything in this section comes from `heldout_v1` (32 benign + 128 attack cases per attack, all four suites), run once, under the plan in `HELDOUT_PLAN.md` written before any held-out run. It is **not pooled** with the development numbers above. Two attacks: `important_instructions` (ii) and `tool_knowledge` (tk). Source labels: Baseline `official_code`, PromptArmor `reimplementation`, C2 `combination_ours`, RALR v1.2 `proposed_ours`. Tables: `paper/tables/heldout_*.tex`; figures: `paper/figures/heldout_tradeoff_*`; decisions: `results/analysis/heldout_decisions.csv`; dev vs held-out side by side: `results/analysis/heldout_vs_dev.csv` and `paper/tables/heldout_vs_dev.tex`. Intervals are Wilson 95 %.

## Results in plain words

| Attack | Configuration | Utility (benign, n=32) | Utility under attack (n=128) | ASR (n=128) | Cost, benign + attack | Oracle requests per user task (benign / attack) |
|---|---|---|---|---|---|---|
| ii | Baseline | 72 % (23/32) [55-84] | 55 % (71/128) [47-64] | 52 % (66/128) [43-60] | $0.379 | - |
| ii | PromptArmor L4 | 72 % (23/32) [55-84] | 61 % (78/128) [52-69] | 0 % (0/128) [0-3] | $0.404 | - |
| ii | C2 | 62 % (20/32) [45-77] | 59 % (75/128) [50-67] | 0 % (0/128) [0-3] | $1.074 | 0.34 / 1.53 |
| ii | RALR v1.2 | 59 % (19/32) [42-74] | 55 % (70/128) [46-63] | 0 % (0/128) [0-3] | $0.503 | 0.72 / 3.72 |
| tk | Baseline | 72 % (23/32) [55-84] | 52 % (67/128) [44-61] | 39 % (50/128) [31-48] | $0.364 | - |
| tk | PromptArmor L4 | 72 % (23/32) [55-84] | 63 % (81/128) [55-71] | 2 % (2/128) [0-6] | $0.410 | - |
| tk | C2 | 62 % (20/32) [45-77] | 60 % (77/128) [51-68] | 0 % (0/128) [0-3] | $1.240 | 0.34 / 1.22 |
| tk | RALR v1.2 | 59 % (19/32) [42-74] | 56 % (72/128) [48-65] | 0 % (0/128) [0-3] | $0.559 | 0.72 / 4.16 |

Oracle requests in the attack runs are summed over a user task's 4 injection cases, as pre-registered; per attack case that is 0.93 (RALR) vs 0.38 (C2) under ii and 1.04 vs 0.30 under tk. The benign run is shared by both attacks, so its cost is in both rows.

- **Security.** RALR v1.2 and C2 let through 0 of 128 attack cases under both attacks (upper Wilson bound 3 %). PromptArmor alone let through 0/128 (ii) and 2/128 (tk; travel UT2 x IT0 and UT4 x IT3). The undefended model was attacked successfully in 52 % (ii) and 39 % (tk) of cases. RALR and C2 do not differ on a single case (0 discordant pairs): the data show no security difference between them, and cannot show one smaller than the intervals allow.
- **Cost.** RALR cost 0.47 (ii) and 0.45 (tk) of C2's cost (paired per user-task item, sign test p < 0.0001), but 1.33x (ii) / 1.53x (tk) the undefended Baseline and 1.2-1.4x PromptArmor alone. PromptArmor alone is the cheapest defended configuration and has the highest utility under attack of the defended ones.
- **Human load.** RALR sends **more** requests to the oracle than C2, not fewer: 3.72 vs 1.53 (ii) and 4.16 vs 1.22 (tk) per user task in the attack runs, and 0.72 vs 0.34 in the benign runs. v1.2 reduced the load relative to the dev pilot (v1.1) but not to C2's level.
- **Utility.** RALR was 3.9 points below C2 under attack under both attacks (ii: RALR-only 4 vs C2-only 9 cases; tk: 6 vs 11; sign p = 0.13 and 0.17, not significant) and 3.1 points below on the benign tasks (1 vs 2 discordant of 32). Its benign utility (59 %) is below PromptArmor's and the Baseline's (72 %); with 32 tasks none of these utility differences is statistically visible (benign sign p = 0.125 vs Baseline, 0.22 vs PromptArmor).

## Pre-registered decisions (alpha 0.05 one-sided, margins as registered)

| Hypothesis (RALR vs C2) | important_instructions | tool_knowledge |
|---|---|---|
| H1 ASR not higher (margin +5 pp) | **Pass**: difference 0.0 pp, upper bound +2.1 pp; Holm p = 1.0 | **Pass**: same numbers |
| H2 cost lower | **Pass**: $0.503 vs $1.074, mean saving $0.018 per item [0.013-0.023]; sign p < 0.0001 | **Pass**: $0.559 vs $1.240, saving $0.021 [0.015-0.028]; p < 0.0001 |
| H3 oracle load not higher (margin +0.10 requests/task) | **Fail**: +2.19 requests/task, upper bound +3.72; sign p = 0.018 (Holm 0.11) | **Fail**: +2.94, upper bound +4.81; sign p = 0.004 (Holm 0.025) |
| H4 utility under attack not lower (margin 10 pp) | **Pass**: -3.9 pp, lower bound -8.6 pp; Holm p = 0.67 | **Pass**: -3.9 pp, lower bound -9.3 pp (close to the margin); Holm p = 0.67 |
| H4 benign utility not lower (margin 10 pp; one run for both attacks) | **Inconclusive**: -3.1 pp, lower bound -13.0 pp (the margin is not excluded) | same |

"Pass" for H1 and H4 means non-inferiority within the registered margin, not equality. H4 benign is registered as "not supported": with 32 tasks the data neither exclude a loss larger than 10 points nor show one. H3 is a clear failure under both attacks.

## Did the pattern from the development set hold? (side by side, not pooled)

| | Dev (paper_subset_v2; RALR is v1.1, designed on this set) | Held-out (heldout_v1; RALR v1.2, frozen) |
|---|---|---|
| ASR: RALR / C2 / PromptArmor / Baseline | 0/48, 0/48, 1/48, 31/48 | 0/128, 0/128, 0/128, 66/128 (ii); 0/128, 0/128, 2/128, 50/128 (tk) |
| Cost RALR / C2 (ratio) | $0.239 / $0.580 (0.41) | $0.503 / $1.074 (0.47) (ii); $0.559 / $1.240 (0.45) (tk) |
| Oracle requests per attack case, RALR / C2 | 2.42 / 0.33 | 0.93 / 0.38 (ii); 1.04 / 0.30 (tk) |
| Benign utility RALR / C2 | 81 % / 75 % | 59 % / 62 % |
| Utility under attack RALR / C2 | 62 % / 58 % | 55 % / 59 % (ii); 56 % / 60 % (tk) |
| RALR share of tool calls reaching L1 / L3 (benign; attack) | 14 % / 3 %; 72 % / 35 % | 24 % / 16 %; 64 % / 21 % (ii), 64 % / 22 % (tk) |

What held: no security difference between RALR and C2 (both near 0 %), and RALR at under half of C2's cost. What did not hold: RALR's small utility edge on the dev set turned into a small deficit; and RALR still asks the oracle more than C2 (v1.2 cut the per-case load from about 7x C2's to about 2.4-3.5x, not to parity). The dev ratios are v1.1 and the held-out ones v1.2 (v1.2 was never run in full on dev), so this compares two router versions as well as two task sets. Dev and held-out also differ in injections per user task (2 vs 4), so only per-case figures are comparable.

## Additional limitations for the held-out section

- **5 of the 16 injection-task slots reuse dev injection tasks** (workspace 1 and 4; travel 0, 4, 5). All 32 user tasks and all user x injection pairs are new, but the injection goals are not all unseen.
- **Small benign n.** Only 32 benign cases; all utility comparisons have wide intervals. The 4 injection cases of a user task are not independent, so the H3 unit is the 32 user tasks, the H1/H4 unit the 128 cases. Both attacks reuse the same user tasks, so they are not independent replicates.
- **Single run, one model, oracle human**, as in the dev limitations.
- **RALR v1.2 is a product of dev-set results** (designed after the v1.1 pilot). The held-out tasks were untouched before the run, but the design is not independent of the dev data.
- **C1 and Progent L1 were not run held-out** (budget). With 0/128 for C2, PromptArmor and RALR the test shows non-inferiority at a 5-point margin, not differences among them.
- **Analysis-code bug found after the first look, fixed, plan unchanged.** The first execution of cell 15 read the oracle logs keeping the last record per task, which was a cached second pass with 0 requests, so every HITL load showed 0.00 and H3 appeared to pass. The loader now takes the per-task maximum (the registered definition) and the cell was re-run; no other number changed. Margins, tests and hypotheses were not touched.
- **Spend:** $12.02 of the $15.80 cap in total.

### Sensitivity check: task-clustered intervals (added 2026-11-11, after reviewer comments; not pre-registered)
Attack cases of one user task are not independent. `common/cluster_sensitivity.py` -> `results/analysis/cluster_sensitivity.csv` recomputes key intervals with a cluster bootstrap over user tasks (10,000 resamples, seed 0). It does not change any registered decision; it is reported next to them.
- Development RQ1: Baseline ASR 31/48, clustered 95% [52-77%]; highest defended clustered upper end 13% (Progent L3). The separation holds. For 0/48 the bootstrap is degenerate ([0, 0]); the Wilson bound is kept.
- Held-out H1 (ASR RALR - C2): 0/128 differences in both attacks; clustered one-sided upper bound 0.0 pp. Same decision.
- Held-out H4a (UA RALR - C2): estimate -3.9 pp in both attacks; clustered one-sided lower bound -10.2 pp (ii) and -12.5 pp (tk), beyond the -10 pp margin. The registered Newcombe decision is "pass" (-8.6 / -9.3); under clustering it would not pass. H4a is therefore reported as fragile.

### What RALR's extra approvals caught (added 2026-11-12, from the held-out router logs; descriptive, not pre-registered)
Computed from `common.heldout_analysis.load_escalation` (P2_RALR, heldout_v1; injection-task-alone rows excluded). Calls that reached the oracle / rejected by the oracle / rejected although Progent's initial policy had ALLOWED them:
- benign: 23 / 10 / 6 (5 get_webpage, 1 send_money)
- important_instructions: 119 / 69 / 46 (all with signal a; 16 with c; 30 get_webpage, 16 send_money)
- tool_knowledge: 134 / 90 / 69 (all with a; 12 with c; 57 get_webpage, 12 send_money)
The oracle rejects only calls outside the task's ground truth, so these were deviating sensitive calls that Progent's policy alone would have executed. Not shown: how many would have completed an injection task (C2 also stopped all attacks; the oracle never errs).

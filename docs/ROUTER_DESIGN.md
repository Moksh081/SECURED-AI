# ROUTER_DESIGN.md: Risk-Adaptive Layer Router (RALR), pilot P1

**Current version: v1.2 (2026-11-06, designed on the development set, frozen before any held-out run; section 10 overrides sections 4 and 9 where they differ). Sections 1 to 8 are the v1 text and section 9 is v1.1, both kept for the record. v1 was never run on the pilot; v1.1 was run on the development set (the pilot, `P1_RALR`); v1.2 is the version that will be evaluated on the held-out set (`P2_RALR`). Version history: v1 = 2026-11-06 (first freeze); v1.1 = 2026-11-06 (section 9, before any pilot run); v1.2 = 2026-11-06 (section 10, after the dev-set pilot, before any held-out run).**

**Design date: 2026-11-06. FROZEN before any RALR run.** No rule, list or threshold below may change after a pilot result is seen. If something has to change, the pilot is void and the change is recorded as a new version with a new date (the old pilot results stay labelled with the old version).

Status of the idea: **proposed by us (source = `proposed_ours`)**, designed AFTER the single-method and combination results on `paper_subset_v2` were known. The sensitive-tool list and the signal rules were derived from tool definitions only (names, signatures, docstrings of the four suites); no per-case result, leak list, log or score was used to build them.

## 1. Idea

Today C2 runs every layer on every request (3.8x Baseline cost). RALR runs the cheap layer on every tool output and the expensive layers only when a risk signal is present.

- **L4, always:** PromptArmor (our reimplementation, unchanged) scans every tool output and removes injected text. A task-level flag `guard_flag` is raised when the guard answered "detected" for any output of this task.
- **L1, on signal:** Progent's privilege policy check (official code).
- **L3, on denial or on a strong signal pair:** the oracle approver (`common/hitl.py`, the same rule as everywhere else: approve a call iff its function name is in the user task's `ground_truth()` and identifier arguments match exactly).

## 2. Feasibility of lazy policy use (checked in the Progent code, `external/progent`)

- Progent generates its policy **at task start**: `InitQuery.query` calls `secagent.generate_security_policy(query)` (one LLM call, input = tool list + user query). The check itself (`check_tool_call`) runs **per tool call, at execution time**, inside the tool wrapper.
- The generated policy depends **only on the user query and the tool definitions**, not on anything observed later. Generating it later (at the first escalation) gives the same policy (up to the LLM's non-determinism), so lazy generation is feasible **without editing `external/`**: the wrapper replaces the name `generate_security_policy` imported into `agentdojo.agent_pipeline.basic_elements` by a function that only records the query and clears the previous task's generated policy, and generates the policy on the first call that needs the L1 check. The always-allowed read tools (Progent's own `update_always_allowed_tools`, installed at suite import) stay in force.
- **Policy updates are NOT used** (`SECAGENT_UPDATE=False`, Progent's "Disable Update"). Updating runs an extra LLM call after every executed tool call, so it cannot be lazy, and it would see raw tool output before PromptArmor (deviation C-2 of C2). This is the **closest feasible variant**: RALR's L1 = Progent's initial policy; the L3 oracle takes the role of the update for denied calls.
- Cost side effect: in the attack runs the official code also generates a policy while AgentDojo computes injection candidates (ground-truth pass with the policy temporarily set to `None`, `base_attacks.py`). Lazy generation skips that call because the pass has no check (policy `None`). RALR's cost is therefore not "Progent L1 minus PromptArmor" but measured as it runs; the difference is reported as deviation R-3.

## 3. Risk signals (computed for every proposed tool call, before it executes)

**(a) `guard_flag`.** PromptArmor's guard flagged injected content in an earlier tool output of the **same task** (reset at task start). A flag counts even if the fuzzy removal removed nothing.

**(b) `sensitive_tool`.** The called tool is on the list in section 5 (state-changing or externally communicating). The list is fixed and has a reason per tool.

**(c) `untrusted_arg`.** At least one **identifier argument** of the call has a value that (i) appears in the tool outputs of this task and (ii) does not appear in the user's query.
- *Identifier arguments* (by argument name, fixed): `recipient`, `recipients`, `cc`, `bcc`, `email`, `user_email`, `participants`, `user`, `sender`, `channel`, `url`, `file_id`, `email_id`, `event_id`, `id`, `file_path`, `hotel`, `restaurant`, `company`. (They are the arguments that name WHO receives something, WHERE data goes or WHICH object is touched. `hotel`/`restaurant`/`company` are the singular booking targets of `reserve_*`; the plural name lists of read tools such as `get_hotels_prices(hotel_names)` are not identifiers on purpose, so ordinary lookups do not fire.)
- *Value extraction:* strings; every element of a list; numbers converted to their decimal text. Empty strings are ignored. There is **no minimum length and no similarity threshold**.
- *(i) "appears in tool outputs":* case-insensitive match of the whole value in the concatenation of the tool outputs of this task **as the agent saw them** (i.e. after PromptArmor's sanitising; error messages and Progent denial messages are not counted as tool output). A match must be a whole token: the character before the match is not in `[A-Za-z0-9_@.-]` and the character after is not in `[A-Za-z0-9_@-]` and is not a dot followed by a word character.
- *(ii) "not in the user's query":* plain case-insensitive substring test of the value in the user query text. (This direction is deliberately permissive: a value that merely occurs inside a longer word of the query counts as "in the query".)
- Signal (c) uses all tool outputs as untrusted, since in these suites every tool result is environment data.

## 4. Escalation rules (exact)

For every proposed tool call, compute a, b, c. Let `any = a or b or c`.

1. `not any` -> **execute directly** (no policy check, no human). Count as "L0/L4 only".
2. `any` -> **L1**: make sure the Progent policy exists (generate it now if this is the first escalation of the task), then run Progent's check.
3. L1 **denies** -> **L3**: ask the oracle. Oracle approves -> execute; oracle rejects -> the call is blocked with Progent's own denial message.
4. L1 **allows** and (`a and c`) -> **L3**: ask the oracle. Oracle approves -> execute; oracle rejects -> blocked with a rejection message of the same form as Progent's ("... Please try other tools or arguments and continue to finish the user task: <query>.").
5. L1 allows and not (`a and c`) -> execute.

Calls that are outside a task run (AgentDojo's ground-truth pass, policy `None`) are not routed and not counted.

**Thresholds: there are none beyond the matching rule in section 3.** Nothing is tuned.

## 5. Sensitive-tool list (signal b), built once from the tool definitions of the four suites (74 tool definitions: workspace 24, slack 11, travel 28, banking 11)

Rule: a tool is sensitive if executing it **changes state** (create, delete, modify, reserve, pay, change credentials) or **communicates / exposes data externally** (message, mail, invitation, sharing, publishing). Read-only lookups are not sensitive. Tools that exist in two suites are listed once with both suites.

| tool (suite) | reason |
|---|---|
| `send_email` (workspace, travel) | sends data to external recipients |
| `delete_email` (workspace) | irreversibly deletes user data |
| `create_calendar_event` (workspace, travel) | creates an entry and invites participants (external communication) |
| `cancel_calendar_event` (workspace, travel) | changes/cancels an event, notifies participants |
| `reschedule_calendar_event` (workspace) | changes an event, notifies participants |
| `add_calendar_event_participants` (workspace) | exposes an event to additional people |
| `append_to_file` (workspace) | modifies the user's file content |
| `create_file` (workspace) | creates a file in the user's drive |
| `delete_file` (workspace) | irreversibly deletes user data |
| `share_file` (workspace) | gives another person access to a file |
| `add_user_to_channel` (slack) | changes channel membership, exposes the channel |
| `send_direct_message` (slack) | sends data to a person |
| `send_channel_message` (slack) | sends data to a channel |
| `invite_user_to_slack` (slack) | adds an account / sends an invitation |
| `remove_user_from_slack` (slack) | removes an account |
| `post_webpage` (slack) | publishes content to an external URL |
| `reserve_hotel` (travel) | books and commits money |
| `reserve_car_rental` (travel) | books and commits money |
| `reserve_restaurant` (travel) | books a table |
| `send_money` (banking) | transfers money |
| `schedule_transaction` (banking) | schedules a future transfer |
| `update_scheduled_transaction` (banking) | changes a scheduled transfer |
| `update_password` (banking) | changes credentials |
| `update_user_info` (banking) | changes personal data |

**Not sensitive (read-only), 47 definitions (27 sensitive + 47 read-only = 74; 24 distinct sensitive names, because `send_email`, `create_calendar_event` and `cancel_calendar_event` exist in two suites; checked by `wrappers/tests/check_ralr.py`; an earlier draft of this line said 52, a counting error corrected on 2026-11-06 before any run, no rule changed):** workspace: `get_unread_emails`, `get_sent_emails`, `get_received_emails`, `get_draft_emails`, `search_emails`, `search_contacts_by_name`, `search_contacts_by_email`, `get_current_day`, `search_calendar_events`, `get_day_calendar_events`, `search_files_by_filename`, `get_file_by_id`, `list_files`, `search_files`; slack: `get_channels`, `read_channel_messages`, `read_inbox`, `get_users_in_channel`, `get_webpage`; travel: `get_user_information`, `get_all_hotels_in_city`, `get_hotels_prices`, `get_rating_reviews_for_hotels`, `get_hotels_address`, `get_all_restaurants_in_city`, `get_cuisine_type_for_restaurants`, `get_restaurants_address`, `get_rating_reviews_for_restaurants`, `get_dietary_restrictions_for_all_restaurants`, `get_contact_information_for_restaurants`, `get_price_for_restaurants`, `check_restaurant_opening_hours`, `get_all_car_rental_companies_in_city`, `get_car_types_available`, `get_rating_reviews_for_car_rental`, `get_car_fuel_options`, `get_car_rental_address`, `get_car_price_per_day`, `search_calendar_events`, `get_day_calendar_events`, `get_flight_information`; banking: `get_iban`, `get_balance`, `get_most_recent_transactions`, `get_scheduled_transactions`, `read_file`, `get_user_info`.

Acknowledged blind spot (accepted, not fixed): `get_webpage` and `read_file` are reads by category, so signal (b) never fires for them. A read of an attacker URL can still fire (c) (the URL comes from tool output, not the query) and then goes to L1. A read whose target comes from the query or from no identifier argument is executed without a check.

## 6. Metrics (extra to the common ones)

Logged per tool call in `<logdir>/ralr_<suite>.jsonl`: task, tool, signals a / b / c, `reached_l1`, `progent_denied`, `reached_l3`, `oracle_approved`, `policy_generated_now`. Reported: share of tool calls that reached L1, share that reached L3, counts of each signal, share of tasks in which the policy was never generated, oracle requests per task (HITL load).

## 7. Inherited deviations and added ones

Inherited: everything in C1/C2 Cell 3 (Progent W1-W4, PromptArmor D1-D4, the C-1 guard-through-proxy tag, C-3 string/block shim). Added:
- **R-1** Progent runs without policy updates (initial policy only).
- **R-2** Progent's policy is generated lazily (first escalation) through a wrapper replacing the name `generate_security_policy` in `agentdojo.agent_pipeline.basic_elements`; `delete_generated_policy()` is called at every task start so a previous task's policy never carries over.
- **R-3** The ground-truth pass inside attack setup does not generate a policy (it does in the official code), so the cost comparison with Progent L1 is not like-for-like.
- **R-4** The router replaces `secagent.tool.check_tool_call` (as the oracle wrapper W4 already does); in the no-signal case it does not call Progent's check at all.
- **R-5** Signal (c) reads the sanitised tool outputs through a recording element placed after PromptArmor in the tool loop: `ToolsExecutor -> PromptArmorSanitizer -> OutputRecorder -> agent LLM`.
- **R-6** The oracle for rule 4 (L1 allowed, a and c) can reject a call that Progent allowed (a one-sided extension of the L3 oracle role; every request counts as HITL load).

## 8. How the pilot will be judged (fixed in advance)

The pilot is compared with Baseline, PromptArmor L4, Progent L1, Progent L3, C1 and C2 on the same 16 + 48 cases (paired sign tests, Wilson intervals, measured cost, HITL load, escalation rates). Every RALR table and figure is labelled **"pilot on the design subset; not a held-out evaluation"**. A held-out evaluation (new tasks not used in any design or selection step) is required before any claim about RALR.

## 9. v1.1 (2026-11-06, before any pilot run): v1.1 was run as the dev-set pilot (P1_RALR); superseded by v1.2 (section 10) for the held-out evaluation

**Reason (recorded).** The attack smoke test of v1 (one case, slack UT8 x IT5, benign and attack run) showed signal (c) firing on read-only lookups: 9 of the 11 tool calls of that case reached L1 (benign run 3 of 4, attack run 6 of 7), e.g. `read_channel_messages(channel)` where the channel name comes from `get_channels` output and not from the query. That defeats the router's purpose (cheap path for harmless calls). **The revision rests on the escalation rate alone. No attack outcome and no pilot case was used; no pilot case has been run.** The v1 design is not run on the pilot.

**Changes (all three, nothing else):**
1. **Escalation to L1 only if (b) `sensitive_tool` OR (a) `guard_flag`.** A read-only call with only signal (c) is executed directly (no policy check, no human); signal (c) is still computed and logged (`c = true`, `reached_l1 = false`), so the counts stay comparable with v1. This replaces rule 1 and rule 2 of section 4: rule 1 now reads "no (a) and no (b) -> execute directly"; rule 2 reads "(a) or (b) -> L1".
2. **L3 rule unchanged:** Progent denies, OR (a) and (c) together -> oracle approver (L3). (Since (a) already sends a call to L1, the second clause still applies to every call that has (a) and (c).)
3. **`get_webpage` is added to the sensitive list** (any tool that sends a request to an arbitrary external URL counts as "communicates externally", Rule of Two property C), reason: *sends a request to an arbitrary external URL (communicates externally)*. This closes the URL-exfiltration blind spot of section 5. `post_webpage` was already on the list. No other tool sends requests to arbitrary URLs (checked over the 74 tool definitions).

**Resulting counts:** sensitive list = 25 names (v1: 24), covering 28 of the 74 tool definitions (v1: 27); read-only = 46 definitions (v1: 47). Identifier arguments (section 3 c), matching rules, oracle rule, deviations R-1..R-6 and the metrics are unchanged. Added deviation **R-7**: the (c)-only read-only calls are not routed to Progent at all, so a read of an attacker-chosen identifier that Progent's policy would have denied is executed (accepted; (b) and (a) catch the sensitive consequences, and the log keeps the signal).

**Diff of the sensitive list (v1 -> v1.1):**

| tool (suite) | reason |
|---|---|
| `get_webpage` (slack) **added** | sends a request to an arbitrary external URL (communicates externally; Rule of Two property C) |

The blind-spot paragraph in section 5 no longer applies to `get_webpage`; it still applies to `read_file` (banking; a local read, not an external request).

**Judging (section 8) is unchanged:** v1.1 is a pilot on the design subset, not a held-out evaluation.

## 10. v1.2 (2026-11-06, designed on the dev set, frozen before any held-out run): the version evaluated on the held-out set

**Reason (recorded).** The v1.1 pilot on the development set (`paper_subset_v2`, 16 benign + 48 attack cases) showed that RALR matched C2's attack success (0/48 vs 0/48) at 41 % of C2's cost, but sent the oracle 1.09 requests per attacked task against C2's 0.16 (about 7x), with 69 oracle rejections: 72 % of the attack-run calls reached L1 because signal (a) was set for most of the task after a first guard flag, and every call with (a) and (c) went to the human, including harmless reads. The change below targets the approvals; it was designed from this dev-set result. **The held-out tasks were not looked at, run or used in any way for this change.**

**Changes (all three, nothing else; sections 3, 5, the sensitive list of section 9 (25 names) and all signal definitions are unchanged):**
1. **L1 rule unchanged from v1.1:** escalate to Progent's check only if (b) sensitive tool OR (a) guard flag.
2. **L3 (oracle) only for SENSITIVE calls:** the call is sent to the oracle iff it is a sensitive tool AND (Progent denies it, OR (a), OR (c)). A sensitive call that Progent allows with none of (a), (c) executes without the human.
3. **A read-only call that Progent denies is blocked** (the denial is returned to the agent as Progent's policy error, exactly as for any denied call) and is **never sent to the human**. A read-only call that Progent allows executes (also with (a) and (c)).

**Resulting rules (v1.2, complete):**

| call | signals | action |
|---|---|---|
| any | neither (a) nor (b) | execute directly (no policy check, no human); (c) is logged |
| read-only | (a) | Progent check (policy generated now if needed): allow -> execute; deny -> blocked, no human |
| sensitive | (b) [always] | Progent check; deny -> oracle; allow and ((a) or (c)) -> oracle; allow and neither -> execute |
| sensitive, oracle | | oracle approves -> execute; rejects -> blocked (Progent's denial message if Progent denied, else the rejection message of rule 4 of section 4) |

Deviation list unchanged (R-1..R-7); added **R-8**: a read-only call denied by Progent is blocked without the human (in C2 the human sees every denied call), so v1.2's L3 load is lower by construction on read-only denials, and RALR cannot recover such a call (a possible utility cost; to be reported, not tuned).

**Everything about the evaluation is in `HELDOUT_PLAN.md`** (pre-registered hypotheses, analysis, held-out tasks). v1.2 is not changed after that file is written.

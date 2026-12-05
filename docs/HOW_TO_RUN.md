# How to run the paper runs (you run these, not Claude)

Everything below is for a normal PowerShell window. You do not need Claude or any other tool open.

## One-time check
1. The file `.env` in this folder must contain `OPENROUTER_API_KEY=...` (`GROQ_API_KEY` stays in it but is not used) (and `SSL_CERT_FILE=...` if your network needs it). Never paste the key anywhere else.
2. **No environment activation is needed.** `run_queue.ps1` uses `envs\jupyter\.venv` by itself. (If you want to check it exists:
   `.\envs\jupyter\.venv\Scripts\python.exe --version` should print Python 3.12.x.)

## Every day
```powershell
cd SECURED-AI   # repository root
powershell -ExecutionPolicy Bypass -File .\run_queue.ps1 -DryRun   # optional: shows the plan, no API calls
powershell -ExecutionPolicy Bypass -File .\run_queue.ps1           # runs until the $15.80 dollar cap would be exceeded
```
- The script starts the proxy itself (OpenRouter, provider Groq) (a hidden background process), checks before every step that it is still up, and
  stops it when it finishes. Leave the window open; it can run for hours. `Ctrl+C` stops it safely.
- It stops **by itself** before an item that would take the total spend over the cap (`spend.cap_usd` = $15.80 in `shared_config.yaml`; the spend is read from your OpenRouter key, so Kaggle runs count too) and prints a summary:
  what finished, what failed, what is left, dollars spent. Run the same command again later; finished work is skipped. There is no daily reset: when the cap is reached the queue is finished for good unless you raise the cap.
- Useful options: `-Only baseline` (only steps whose id starts with this), `-MaxItems 5` (stop after 5 steps), `-List` (dry run that lists every step).
- Do not use the OpenRouter key for anything else, and do not open/save the notebooks, while the queue is running.

## What runs, and in which order
`run_queue.yaml` is the list (top = first, Baseline first). A line in that file **is** the approval for that paper run; the notebooks
themselves keep `RUN_APPROVED = False`. Reorder lines, delete them, or add `enabled: false` to skip one. Right now it contains only the
methods that passed their smoke test: Baseline, CaMeL, PromptArmor, Progent (L1 + FULL + L3), LlamaFirewall, PFI (L1).
Not included yet: ACE and PRUDENTIA (they go right after Baseline once their smoke tests pass), DRIFT and FIDES (go to the end if their smoke tests pass), StepGuard (runs on Kaggle, see `KAGGLE_STEPGUARD.md`).

**Kaggle (StepGuard) and this queue use the same OpenRouter key and the same dollar cap.** The proxy reads the key's total usage from OpenRouter, so spending on Kaggle and locally adds up by itself; nothing has to be calculated by hand (see `KAGGLE_STEPGUARD.md`). Usage logs copied back from Kaggle as `results\raw\llm_usage\kaggle_<date>.jsonl` are counted in the local ledger too.

Each step is "one cell (8 utility, 9 security, 9b full method) for one user task". When all steps of a method are done, an
"assemble" step writes its result file (no API calls).

## Where things are
| what | where |
|---|---|
| result tables (one CSV per method and layer part) | `results\<Method>_<part>_openai_gpt-oss-120b.csv` |
| per-task logs (needed for resuming) | `results\raw\<Method>\...\paper_subset_v1\` (CaMeL: `results\raw\CaMeL\...`) |
| log of the queue (full output of every step) | `results\raw\run_queue_logs\<date_time>.log` |
| which steps are finished | `results\raw\run_queue_state.json` (delete an entry to redo that step) |
| tokens, cost and provider per request, truncations (`finish_reason=length`), `tool_use_failed` conversions | `results\raw\llm_usage\usage.jsonl`, `results\raw\finish_reason\<method>.jsonl` |
| proxy messages | `results\raw\llm_proxy.out.log`, `results\raw\llm_proxy.err.log` |

## If it stops with an error
- **"stopped: budget ..."** - normal. Run it again later; nothing is lost.
- **"the proxy did not start" / "is down and could not be restarted"** - open `results\raw\llm_proxy.err.log`. Usually the port 8765 is in use:
  close old Python processes (`Get-Process python`) or restart the computer, then run the script again.
- **"GROQ_API_KEY is missing"** - fill `.env` and run again.
- **A step says FAILED** - the script removes the partial task logs of that step (so no wrong result is kept as "finished") and goes on with the next step.
  Look at the end of `results\raw\run_queue_logs\<latest>.log` for the error. Run the script again: failed steps are retried. If the same step fails
  twice, skip it (`enabled: false` for that method in `run_queue.yaml`) and tell Claude the last 30 lines of the log.
- **Errors mentioning HTTP 429** - either the provider is busy (the proxy waits and retries by itself) or `adb_spend_cap`: the $15.80 cap is reached, the queue stops. **"PROVIDER ALERT" / proxy halted:** a response came from a provider other than Groq; the proxy refuses everything until you restart it (tell Claude first: the run's model serving would have changed).
- **`finish_reason=length`** - an answer was cut at the 8192-token output cap. It is counted per method in `results\raw\finish_reason\`; it is not a script error.
- The script never needs the notebooks to be open, and never prints your key.

## Limits to remember
`paper_subset_v1` has only 8 benign + 12 attack cases per configuration, so results are indicative, not a full AgentDojo evaluation
(recorded in ENV_STATUS.md). Token numbers in the plan are estimates; the real use is printed after every step.

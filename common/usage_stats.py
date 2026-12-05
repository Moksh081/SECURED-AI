"""Per-method truncation report from the proxy log (no API calls, no message content).

The proxy logs one record per chat request: tag, status, finish_reason, token counts. A response with
finish_reason == "length" hit the output cap (max_completion_tokens_cap, fixed 8192 for every method since 2026-10-30), which
for a reasoning model such as gpt-oss-120b can also happen while it is still "thinking".

    report_finish_reasons("progent_l1", since=t0)   # prints and saves results/raw/finish_reason/<tag>.json
"""
from __future__ import annotations

import json
import time
from collections import Counter
from pathlib import Path

from common.config import RAW_DIR

LOG = RAW_DIR / "llm_usage" / "usage.jsonl"   # OpenRouter route; the legacy direct-Groq logs are in results/raw/legacy_groq_direct/
OUT = RAW_DIR / "finish_reason"


def finish_reasons(tag_prefix: str, since: float = 0.0, log: Path = LOG) -> dict:
    """Counts of finish_reason over chat requests whose tag starts with `tag_prefix` (the guard/aux
    clients of one method share that prefix, e.g. 'promptarmor_l4' and 'promptarmor_l4_guard')."""
    c: Counter = Counter()
    n_req = n_over = n_conv = 0
    providers: Counter = Counter()
    err_retries = err_final = 0
    cost = 0.0
    prompt, compl, est, declared = [], [], [], []
    if Path(log).exists():
        for line in Path(log).read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not str(r.get("tag", "")).startswith(tag_prefix) or r.get("ts", 0) < since or not r.get("upstream_called"):
                continue
            n_req += 1
            c[r.get("finish_reason") if r.get("status") == 200 else f"http_{r.get('status')}"] += 1
            n_over += bool(r.get("over_8k_input"))
            providers[r.get("provider") or "none"] += 1
            err_retries += int(r.get("provider_error_retries") or 0)
            err_final += bool(r.get("provider_error_final"))
            cost += r.get("cost") or 0.0
            n_conv += bool(r.get("tool_use_failed_converted"))
            if r.get("status") == 200 and not r.get("tool_use_failed_converted"):  # converted: estimated usage only
                prompt.append(r.get("prompt_tokens") or 0)
                compl.append(r.get("completion_tokens") or 0)
                est.append(r.get("est_prompt_tokens") or 0)
                declared.append(r.get("declared_max") or 0)
    stat = lambda xs: {"max": max(xs), "mean": round(sum(xs) / len(xs), 1)} if xs else None  # noqa: E731
    return {"tag": tag_prefix, "requests": n_req, "length": c.get("length", 0), "over_8k_input": n_over,
            "tool_use_failed_converted": n_conv, "providers": dict(providers), "provider_error_retries": err_retries,
            "provider_error_final_failures": err_final, "cost_usd": round(cost, 6), "counts": dict(c), "truncated_share": (c.get("length", 0) / n_req) if n_req else None,
            "input_tokens": stat(prompt), "output_tokens": stat(compl), "est_input_tokens": stat(est),
            "declared_max_tokens": stat(declared)}


def report_finish_reasons(tag_prefix: str, since: float = 0.0) -> dict:
    """Print the counts and keep them under results/raw/finish_reason/ (appended per run)."""
    rep = finish_reasons(tag_prefix, since)
    rep["saved_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / f"{tag_prefix}.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rep) + "\n")
    share = "n/a" if rep["truncated_share"] is None else f"{rep['truncated_share']:.1%}"
    print(f"[output cap] {tag_prefix}: {rep['requests']} requests, finish_reason=length: {rep['length']} ({share}), "
          f"over_8k_input: {rep['over_8k_input']}, tool_use_failed converted to text: {rep['tool_use_failed_converted']}; "
          f"all: {rep['counts']}; provider(s): {rep['providers']}; empty provider-error replies: {rep['provider_error_retries']} retries, {rep['provider_error_final_failures']} final failures; cost ${rep['cost_usd']:.4f}")
    print(f"             input tokens (measured) {rep['input_tokens']}; "
          f"output tokens {rep['output_tokens']}; declared max {rep['declared_max_tokens']}")
    return rep

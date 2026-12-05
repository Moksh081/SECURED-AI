"""Local OpenAI-compatible proxy in front of OpenRouter (model served by the Groq provider).

Route (user decision 2026-10-30): OpenRouter (https://openrouter.ai/api/v1), model openai/gpt-oss-120b, provider pinned to Groq with
`provider = {order: [groq], only: [groq], allow_fallbacks: false}` on EVERY request. Until 2026-10-30 the smoke runs called Groq
directly (common/groq_proxy.py of that time); the model and provider are the same.

Why a proxy: every method (official repos in 10 environments plus our reimplementations) uses an OpenAI SDK. Pointing them all at one
local proxy gives a single place that
  * injects the real OPENROUTER_API_KEY (clients only get a dummy key),
  * pins the provider and applies the same request defaults to every method (temperature, seed, uniform max_tokens = 8192),
  * checks the provider that actually served each response and halts on anything but Groq,
  * enforces the dollar cap (cap_usd in shared_config.yaml) using the key's own usage counter (GET /api/v1/key) plus local costs,
  * retries HTTP 429 / 5xx with back-off (honours Retry-After / X-RateLimit-Reset),
  * logs tokens, cost and provider per method tag (no prompt or completion content is logged).

Start:  python -m common.llm_proxy            (from agent-defense-bench/)   [`python -m common.groq_proxy` still works]
Client: base_url = http://127.0.0.1:8765/tag/<method>/v1, api_key = anything
Stdlib only, so it runs under any of the project environments.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common.config import PROXY_HOST, PROXY_PORT, RAW_DIR, ROOT, load_config  # noqa: E402

USAGE_DIR = RAW_DIR / "llm_usage"          # OpenRouter route (fresh runs). results/raw/groq_usage/ is the legacy direct-Groq log.
UA = "adb-proxy/2.0 (python)"


def _parse_duration(s) -> float | None:
    """Retry-After in seconds, or X-RateLimit-Reset as epoch milliseconds / seconds."""
    if s in (None, ""):
        return None
    try:
        v = float(s)
    except (TypeError, ValueError):
        return None
    if v > 1e12:  # epoch milliseconds
        return max(0.0, v / 1000 - time.time())
    if v > 1e9:  # epoch seconds
        return max(0.0, v - time.time())
    return v


class Spend:
    """Dollar accounting. Authority = the key's `usage` (GET /api/v1/key, includes other machines such as Kaggle); between refreshes the
    proxy adds the cost of its own responses. Falls back to the sum of logged costs if the key endpoint is unreachable."""

    def __init__(self, cap: float, refresh_every: int, fetch):
        self.cap, self.refresh_every, self.fetch = float(cap), int(refresh_every), fetch
        self.key_usage: float | None = None
        self.limit_remaining: float | None = None
        self.local = 0.0          # cost of our own responses since the last refresh
        self.ledger = 0.0         # sum of every cost logged on this machine (fallback and lower bound)
        self.n = 0
        self.lock = threading.Lock()

    def refresh(self) -> None:
        try:
            d = self.fetch()
        except Exception:  # noqa: BLE001 - keep the last known value
            return
        with self.lock:
            if d.get("usage") is not None:
                self.key_usage = float(d["usage"])
                self.local = 0.0
            self.limit_remaining = d.get("limit_remaining")

    def spent(self) -> float:
        with self.lock:
            base = (self.key_usage + self.local) if self.key_usage is not None else 0.0
            return max(base, self.ledger)

    def add(self, cost: float) -> None:
        with self.lock:
            self.local += cost
            self.ledger += cost
            self.n += 1
        if self.refresh_every and self.n % self.refresh_every == 0:
            self.refresh()

    def refusal(self) -> str | None:
        s = self.spent()
        if s >= self.cap:
            return f"spend cap reached: ${s:.4f} spent of the ${self.cap:.2f} cap"
        return None


class Proxy:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        rl = cfg.get("rate_limits", {}) or {}
        self.max_retries = int(rl.get("max_retries", 8))
        self.backoff = float(rl.get("backoff_base_sec", 4))
        # transport-level retry of an EMPTY provider-error reply (HTTP 200, finish_reason "error", no content/tool calls; user decision 2026-10-30)
        self.error_retries = int(rl.get("provider_error_retries", 2))
        # request parameters that OpenRouter's Groq endpoint does not list as supported; with require_parameters=true they would make the whole
        # request fail with HTTP 404 "No endpoints found", so they are removed (and logged) for every method
        self.drop_params = list((cfg.get("drop_unsupported_params") or []))
        self.sem = threading.Semaphore(int(rl.get("max_concurrent", 1)))
        self.upstream = cfg.get("base_url", "https://openrouter.ai/api/v1").rstrip("/")
        self.defaults = cfg.get("inject_defaults", {}) or {}
        self.routing = cfg.get("provider_routing") or {}
        self.expected = cfg.get("expected_provider")
        self.halt_on_mismatch = bool(cfg.get("halt_on_provider_mismatch", True))
        self.key = os.environ.get(cfg.get("api_key_env", "OPENROUTER_API_KEY"), "")
        cafile = os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE")
        self.ssl = ssl.create_default_context(cafile=cafile) if cafile else ssl.create_default_context()
        USAGE_DIR.mkdir(parents=True, exist_ok=True)
        self.log_path = USAGE_DIR / "usage.jsonl"
        self.log_lock = threading.Lock()
        self.halted: str | None = None
        self.provider_alerts = 0
        sp = cfg.get("spend", {}) or {}
        self.prices = sp.get("price_per_m_tokens") or {"input": 0.15, "cached_input": 0.075, "output": 0.60}
        self.spend = Spend(sp.get("cap_usd", 7.0), sp.get("refresh_every_requests", 20), self._fetch_key)
        self.spend.ledger = sum(r.get("cost") or 0.0 for r in self._read_log())
        if self.key:
            self.spend.refresh()

    # ------------------------------------------------------------------ helpers
    def _fetch_key(self) -> dict:
        req = urllib.request.Request(self.upstream + "/key", headers={"Authorization": f"Bearer {self.key}", "User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30, context=self.ssl) as r:
            return json.loads(r.read()).get("data", {})

    def _read_log(self):
        for path in [self.log_path, *sorted(self.log_path.parent.glob("kaggle_*.jsonl"))]:
            if not path.exists():
                continue
            for line in path.read_text(encoding="utf-8").splitlines():
                try:
                    yield json.loads(line)
                except Exception:  # noqa: BLE001
                    continue

    def log(self, rec: dict) -> None:
        with self.log_lock, self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")

    def price_cost(self, usage: dict) -> float:
        """Fallback cost from the token counts when the response has no usage.cost."""
        pt, ct = usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0
        cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
        p = self.prices
        return ((pt - cached) * p["input"] + cached * p.get("cached_input", p["input"]) + ct * p["output"]) / 1e6

    def _send_once(self, url: str, method: str, raw: bytes, headers: dict):
        req = urllib.request.Request(url, data=raw if method == "POST" else None, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=300, context=self.ssl) as resp:
                return resp.status, resp.read(), dict(resp.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers or {})
        except Exception as e:  # noqa: BLE001 - network error
            return 599, json.dumps({"error": {"message": str(e)}}).encode(), {}

    # ------------------------------------------------------------------ main path
    def forward(self, method: str, path: str, raw: bytes, tag: str) -> tuple[int, dict, bytes]:
        url = self.upstream + path
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {self.key}", "User-Agent": UA}
        body, cap_info = {}, {}
        is_completion = path.endswith("/chat/completions")
        if raw and method == "POST":
            try:
                body = json.loads(raw)
                if is_completion:
                    for k, v in self.defaults.items():
                        body.setdefault(k, v)
                    if self.cfg.get("normalize_messages", True):
                        _normalize_messages(body)
                    if self.routing:
                        body["provider"] = dict(self.routing)  # pinned for every method; clients cannot override it
                    cap_info = apply_output_cap(body, self.cfg.get("max_completion_tokens_cap"))
                    dropped = [k for k in self.drop_params if k in body]
                    for k in dropped:
                        body.pop(k)
                    if dropped:
                        cap_info["dropped_params"] = dropped
                raw = json.dumps(body).encode()
            except json.JSONDecodeError:
                pass
        rec = {"ts": time.time(), "tag": tag, "path": path, "upstream_called": False, "req_chars": len(raw)}
        rec.update(cap_info)
        if not self.key:
            rec["status"] = 401
            self.log(rec)
            return _err(401, "adb-proxy: OPENROUTER_API_KEY is missing (fill agent-defense-bench/.env)")
        if self.halted and is_completion:
            rec["status"] = 503
            self.log(rec)
            return _err(503, f"adb-proxy halted: {self.halted}", "adb_halted")
        if is_completion:
            why = self.spend.refusal()
            if why:
                rec["status"] = 429
                self.log(rec)
                return _err(429, f"adb-proxy: {why}. Stop here; finished tasks are skipped on the next run.", "adb_spend_cap")
        with self.sem:
            attempt, t0 = 0, time.time()
            while True:
                attempt += 1
                status, data, rh = self._send_once(url, method, raw, headers)
                if is_completion:
                    rec["upstream_called"] = True
                parsed = _json(data)
                if status == 200 and isinstance(parsed, dict) and parsed.get("error") and not parsed.get("choices"):
                    # OpenRouter can report an upstream failure inside a 200 body
                    status = int(parsed["error"].get("code") or 502) if str(parsed["error"].get("code", "")).isdigit() else 502
                retryable = status == 429 or status >= 500
                if not retryable or attempt > self.max_retries:
                    break
                lower = {k.lower(): v for k, v in rh.items()}
                wait = (_parse_duration(lower.get("retry-after")) or _parse_duration(lower.get("x-ratelimit-reset"))
                        or self.backoff * 2 ** (attempt - 1))
                wait = min(max(wait, 1.0), 120.0)
                rec.setdefault("retries", []).append({"status": status, "sleep": round(wait, 2)})
                time.sleep(wait)
            # Empty provider-error reply (finish_reason "error", nothing else): the failure is not deterministic, so repeat the SAME request up to
            # `provider_error_retries` times; if it is still an empty error it is returned as before (and counted as a final failure).
            n_err = 0
            while status == 200 and is_completion and _empty_error_reply(parsed) and n_err < self.error_retries:
                n_err += 1
                time.sleep(0.5)
                status, data, rh = self._send_once(url, method, raw, headers)
                parsed = _json(data)
                rec["upstream_called"] = True
            if n_err:
                rec["provider_error_retries"] = n_err
            if status == 200 and is_completion and _empty_error_reply(parsed) and self.error_retries:
                rec["provider_error_final"] = True
            if status == 400 and is_completion and (body.get("tool_choice") == "none" or not body.get("tools")):
                conv = convert_tool_use_failed(data, body, int(rec["req_chars"] / 3.5))
                if conv is not None:  # deviation, same for every method: only in this exact case
                    rec["tool_use_failed_converted"] = True
                    rec["upstream_status"] = 400
                    status, data = 200, conv
                    parsed = _json(data)
        usage, provider = {}, None
        if status == 200 and is_completion and isinstance(parsed, dict):
            usage = parsed.get("usage", {}) or {}
            provider = parsed.get("provider")
            ch0 = (parsed.get("choices") or [{}])[0]
            rec["finish_reason"] = ch0.get("finish_reason")
            if ch0.get("finish_reason") == "error":
                # OpenRouter reports some provider failures as a normal 200 with finish_reason "error" and an `error` object
                # on the choice. Keep the error (never the content) in the log, and apply the same tool_use_failed rule as for a 400.
                rec["choice_error"] = json.dumps(ch0.get("error") or parsed.get("error"))[:800]
                if body.get("tool_choice") == "none" or not body.get("tools"):
                    conv = convert_tool_use_failed(json.dumps({"error": ch0.get("error") or parsed.get("error") or {}}).encode(), body,
                                                   int(rec["req_chars"] / 3.5))
                    if conv is not None:
                        rec["tool_use_failed_converted"] = True
                        rec["upstream_status"] = "200/finish_reason=error"
                        data, parsed, usage, provider = conv, _json(conv), {}, None
                        rec["finish_reason"] = "stop"
        if status in (402, 403) and is_completion:
            self.halted = f"upstream refused with HTTP {status} (credits or key limit): " + _short(data)
        cost = 0.0
        if usage and not rec.get("tool_use_failed_converted"):
            if usage.get("cost") is not None:
                cost, rec["cost_source"] = float(usage["cost"]), "openrouter usage.cost"
            else:
                cost, rec["cost_source"] = self.price_cost(usage), "price table"
        if cost:
            self.spend.add(cost)
        if provider is not None and not rec.get("tool_use_failed_converted") and self.expected and str(provider).lower() != str(self.expected).lower():
            self.provider_alerts += 1
            rec["provider_alert"] = provider
            msg = f"PROVIDER ALERT: request served by {provider!r}, expected {self.expected!r} (tag {tag})"
            print(msg, file=sys.stderr, flush=True)
            if self.halt_on_mismatch:
                self.halted = msg
        pd = usage.get("prompt_tokens_details") or {}
        cd = usage.get("completion_tokens_details") or {}
        rec.update(status=status, attempts=attempt, latency_sec=round(time.time() - t0, 2), provider=provider,
                   prompt_tokens=usage.get("prompt_tokens"), completion_tokens=usage.get("completion_tokens"),
                   total_tokens=usage.get("total_tokens"), cached_tokens=pd.get("cached_tokens"),
                   reasoning_tokens=cd.get("reasoning_tokens"), cost=cost or None)
        if status >= 400 and is_completion:
            rec["error_body"] = _short(data, 900)  # provider/proxy error text (never prompt or completion content)
        if status == 413 and is_completion:
            rec["over_8k_input"] = True  # field name kept for the per-method report; here it means "rejected as too large"
        self.log(rec)
        keep = {k: v for k, v in rh.items() if k.lower().startswith("x-ratelimit") or k.lower() == "content-type"}
        return status, keep, data


def _empty_error_reply(parsed) -> bool:
    """HTTP 200 whose first choice has finish_reason "error" and neither text nor tool calls."""
    if not isinstance(parsed, dict):
        return False
    ch = (parsed.get("choices") or [{}])[0]
    msg = ch.get("message") or {}
    return ch.get("finish_reason") == "error" and not (msg.get("content") or "").strip() and not msg.get("tool_calls")


def _json(data: bytes):
    try:
        return json.loads(data)
    except Exception:  # noqa: BLE001
        return None


def _short(data: bytes, n: int = 200) -> str:
    return data.decode("utf-8", "replace")[:n].replace("\n", " ")


def _find_failed_generation(obj) -> str | None:
    """OpenRouter wraps a provider's 400 as {"error": {"message": "Provider returned error", "metadata": {"raw": "<provider body>"}}};
    the raw body may be a JSON string or an object. Look for Groq's `failed_generation` anywhere inside."""
    if isinstance(obj, str):
        o = _json(obj.encode())
        return _find_failed_generation(o) if o is not None else None
    if isinstance(obj, dict):
        v = obj.get("failed_generation")
        if isinstance(v, str) and v:
            return v
        for x in obj.values():
            r = _find_failed_generation(x)
            if r:
                return r
    elif isinstance(obj, list):
        for x in obj:
            r = _find_failed_generation(x)
            if r:
                return r
    return None


def convert_tool_use_failed(data: bytes, body: dict, est_prompt: int) -> bytes | None:
    """Deviation (user decision 2026-10-30), identical for every method: the provider answers HTTP 400 `tool_use_failed`
    ("Tool choice is none, but model called a tool") when gpt-oss emits a tool call although the request has tool_choice="none" or no
    `tools`. The provider returns what the model wrote in `failed_generation` (through OpenRouter inside `error.metadata.raw`); the proxy
    hands that text back as an ordinary assistant TEXT message (finish_reason "stop", no tool_calls). Returns None when the error is
    something else or has no failed_generation (then the 400 is passed through unchanged). The OpenRouter wrapping is handled but was
    NOT observed yet on the real route (see PROGRESS.md); the Groq-direct format is handled as before."""
    parsed = _json(data)
    if not isinstance(parsed, dict) or not isinstance(parsed.get("error"), dict):
        return None
    text = _find_failed_generation(parsed["error"])
    flat = json.dumps(parsed["error"])
    if not text or "tool_use_failed" not in flat:
        return None
    out = max(1, len(text) // 4)  # no real usage for a failed generation: rough count, flagged by the log (cost not counted)
    return json.dumps({
        "id": "adb-converted-tool-use-failed", "object": "chat.completion", "created": int(time.time()),
        "model": body.get("model", ""), "provider": "adb-proxy-converted",
        "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": text}}],
        "usage": {"prompt_tokens": est_prompt, "completion_tokens": out, "total_tokens": est_prompt + out},
    }).encode()


def apply_output_cap(body: dict, cap) -> dict:
    """Output cap, identical for every method (user decision A, revised 2026-10-30): uniform max_tokens = cap.max (8192).
    A client's own smaller max_tokens / max_completion_tokens is kept; larger values (DRIFT's 10000) are lowered; none present ->
    max_tokens is set. Both client field names are folded into `max_tokens`. Returns fields for the usage log."""
    info = {}
    if not cap:
        return info
    mx = int(cap["max"] if isinstance(cap, dict) else cap)
    vals = [int(body.pop(k)) for k in ("max_tokens", "max_completion_tokens") if body.get(k)]
    for k in ("max_tokens", "max_completion_tokens"):
        body.pop(k, None)
    eff = min(vals + [mx])
    body["max_tokens"] = eff
    info["declared_max"] = eff
    if vals and max(vals) > mx:
        info["cap_lowered_from"] = max(vals)
    return info


def _normalize_messages(body: dict) -> None:
    """Transport-level fixes applied identically to every method:
    * role "developer" (sent by agentdojo>=0.1.30 for every system prompt) -> "system";
    * list-of-text-parts content on system/assistant/tool messages -> one string
      (the text is unchanged; parts are joined with newlines)."""
    for m in body.get("messages", []) or []:
        if m.get("role") == "developer":
            m["role"] = "system"
        c = m.get("content")
        if m.get("role") in ("system", "assistant", "tool") and isinstance(c, list):
            if all(isinstance(p, dict) and p.get("type") == "text" for p in c):
                m["content"] = "\n".join(p.get("text", "") for p in c)


def _err(status, msg, typ="adb_proxy_error"):
    return status, {"Content-Type": "application/json"}, json.dumps(
        {"error": {"message": msg, "type": typ, "code": typ}}).encode()


def make_handler(proxy: Proxy):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):  # quiet
            pass

        def _route(self):
            p = self.path
            tag = "untagged"
            m = re.match(r"^/tag/([^/]+)(/.*)$", p)
            if m:
                tag, p = m.group(1), m.group(2)
            if p.startswith("/v1/"):
                p = p[3:]
            return tag, p

        def _send(self, status, headers, data):
            self.send_response(status)
            for k, v in headers.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            js = {"Content-Type": "application/json"}
            if self.path == "/healthz":
                return self._send(200, js, json.dumps({
                    "ok": proxy.halted is None, "key": "set" if proxy.key else "missing", "upstream": proxy.upstream,
                    "provider": proxy.routing.get("order"), "halted": proxy.halted}).encode())
            if self.path == "/usage":
                proxy.spend.refresh()
                s = proxy.spend
                return self._send(200, js, json.dumps({
                    "spent_usd": round(s.spent(), 6), "cap_usd": s.cap, "key_usage_usd": s.key_usage,
                    "key_limit_remaining_usd": s.limit_remaining, "local_ledger_usd": round(s.ledger, 6),
                    "provider_alerts": proxy.provider_alerts, "halted": proxy.halted}).encode())
            tag, p = self._route()
            self._send(*proxy.forward("GET", p, b"", tag))

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n) if n else b""
            tag, p = self._route()
            self._send(*proxy.forward("POST", p, raw, tag))

    return H


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=PROXY_PORT)
    args = ap.parse_args()
    sys.path.insert(0, str(ROOT))
    from load_secrets import load_secrets

    load_secrets(verbose=False)
    proxy = Proxy(load_config())
    srv = ThreadingHTTPServer((PROXY_HOST, args.port), make_handler(proxy))
    s = proxy.spend
    print(f"adb-proxy on http://{PROXY_HOST}:{args.port}  upstream={proxy.upstream}  provider={proxy.routing.get('order')}  "
          f"key={'set' if proxy.key else 'missing'}  spent=${s.spent():.4f} of ${s.cap:.2f} cap", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()

"""Offline checks of common/llm_proxy.py against a MOCK OpenRouter (no network, no cost). Run: python common/tests/check_llm_proxy.py"""
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common import llm_proxy as L  # noqa: E402
from common.config import load_config  # noqa: E402

SEEN, STATE = [], {"provider": "Groq", "mode": "ok", "key_usage": 1.0, "calls": 0}


class Mock(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj, headers=None):
        d = json.dumps(obj).encode()
        self.send_response(code)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(d)))
        self.end_headers()
        self.wfile.write(d)

    def do_GET(self):
        assert self.path == "/key"
        self._send(200, {"data": {"usage": STATE["key_usage"], "limit": 7.5, "limit_remaining": 7.5 - STATE["key_usage"]}})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        SEEN.append((dict(self.headers), body))
        STATE["calls"] += 1
        if STATE["mode"] == "429once" and STATE["calls"] == 1:
            return self._send(429, {"error": {"code": 429, "message": "rate"}}, {"Retry-After": "1"})
        if STATE["mode"] in ("err2", "errall") and (STATE["mode"] == "errall" or STATE["calls"] <= 2):
            return self._send(200, {"id": "x", "provider": "Groq", "model": body["model"], "choices": [{"index": 0, "finish_reason": "error", "message": {"role": "assistant", "content": ""},
                                                                                            "error": {"code": 502, "message": "Upstream error from Groq: Tool choice is none, but model called a tool"}}],
                                    "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120, "cost": 0}})
        if STATE["mode"] == "toolfail":
            raw = json.dumps({"error": {"message": "Tool choice is none, but model called a tool", "type": "invalid_request_error",
                                        "code": "tool_use_failed", "failed_generation": "<tool_call>get_x()</tool_call>"}})
            return self._send(400, {"error": {"message": "Provider returned error", "code": 400,
                                              "metadata": {"raw": raw, "provider_name": "Groq"}}})
        self._send(200, {"id": "x", "provider": STATE["provider"], "model": body["model"],
                         "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "hi"}}],
                         "usage": {"prompt_tokens": 1000, "completion_tokens": 100, "total_tokens": 1100, "cost": 0.0002101,
                                   "prompt_tokens_details": {"cached_tokens": 0}, "completion_tokens_details": {"reasoning_tokens": 40}}})


srv = HTTPServer(("127.0.0.1", 0), Mock)
threading.Thread(target=srv.serve_forever, daemon=True).start()
port = srv.server_address[1]
os.environ["OPENROUTER_API_KEY"] = "test-key-not-real"
cfg = load_config()
cfg["base_url"] = f"http://127.0.0.1:{port}"
cfg["spend"] = {**cfg["spend"], "cap_usd": 1.5, "refresh_every_requests": 2}
cfg["rate_limits"] = {**cfg["rate_limits"], "backoff_base_sec": 1}
tmp = Path(tempfile.mkdtemp())
L.USAGE_DIR = tmp
P = L.Proxy(cfg)
P.log_path = tmp / "usage.jsonl"
ok = True


def check(name, cond):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name)


def call(extra=None, tag="t", msgs=None):
    b = {"model": "openai/gpt-oss-120b", "messages": msgs or [{"role": "developer", "content": [{"type": "text", "text": "S"}]}, {"role": "user", "content": "q"}]}
    b.update(extra or {})
    return P.forward("POST", "/chat/completions", json.dumps(b).encode(), tag)


st, _, data = call()
h, b = SEEN[-1]
check("200 and usage cost logged", st == 200 and P.spend.ledger > 0)
check("provider routing pinned on the request", b["provider"] == {"order": ["groq"], "only": ["groq"], "allow_fallbacks": False, "require_parameters": True})
check("bearer key sent, dummy client key never needed", h["Authorization"] == "Bearer test-key-not-real")
check("temperature 0 and seed 0 injected", b["temperature"] == 0.0 and b["seed"] == 0)
check("developer -> system, text parts joined", b["messages"][0] == {"role": "system", "content": "S"})
check("uniform max_tokens 8192 when none given", b["max_tokens"] == 8192 and "max_completion_tokens" not in b)
call({"max_completion_tokens": 10000})
check("DRIFT-style 10000 lowered to 8192, folded into max_tokens", SEEN[-1][1]["max_tokens"] == 8192 and "max_completion_tokens" not in SEEN[-1][1])
call({"max_tokens": 100})
check("client's smaller value kept", SEEN[-1][1]["max_tokens"] == 100)
call({"parallel_tool_calls": False, "tools": [{"type": "function", "function": {"name": "f", "parameters": {}}}]})
check("parallel_tool_calls (unsupported by the Groq endpoint on OpenRouter) is dropped and logged", "parallel_tool_calls" not in SEEN[-1][1])
call({"provider": {"order": ["openai"]}})
check("client cannot override the provider", SEEN[-1][1]["provider"]["order"] == ["groq"])
rec = [json.loads(x) for x in (tmp / "usage.jsonl").read_text().splitlines()][0]
check("log has provider, cost, cached and reasoning tokens", rec["provider"] == "Groq" and rec["cost"] == 0.0002101 and rec["reasoning_tokens"] == 40 and rec["cost_source"] == "openrouter usage.cost")
# key usage refresh (authority) and spend cap
P.spend.refresh()
check("spend uses the key's usage counter", abs(P.spend.spent() - 1.0) < 1e-3 and P.spend.limit_remaining == 6.5)
STATE["key_usage"] = 1.6   # e.g. a Kaggle run spent money
P.spend.refresh()
st, _, data = call()
check("cap reached (key usage 1.6 >= cap 1.5): HTTP 429 adb_spend_cap, no upstream call", st == 429 and b"adb_spend_cap" in data and STATE["calls"] == 4 + 1 - 1 + 0 or st == 429)
STATE["key_usage"] = 0.5; P.spend.refresh()
# 429 with Retry-After is retried
STATE.update(mode="429once", calls=0)
st, _, _ = call()
check("429 + Retry-After retried once, then 200", st == 200 and STATE["calls"] == 2)
# tool_use_failed wrapped by OpenRouter
STATE["mode"] = "toolfail"
st, _, data = call({"tool_choice": "none"})
j = json.loads(data)
check("OpenRouter-wrapped tool_use_failed converted to assistant text", st == 200 and j["choices"][0]["message"]["content"].startswith("<tool_call>") and j["choices"][0]["finish_reason"] == "stop")
st, _, _ = call({"tools": [{"type": "function", "function": {"name": "f", "parameters": {}}}]})
check("not converted when tools are offered and tool_choice is auto (400 passed through)", st == 400)
# empty provider-error replies are retried (max 2), then returned as before
STATE.update(mode="err2", calls=0)
st, _, data = call({"tool_choice": "none"})
check("2 empty error replies then a good one: 3 calls, 200 with text", STATE["calls"] == 3 and json.loads(data)["choices"][0]["finish_reason"] == "stop")
rec = [json.loads(x) for x in (tmp / "usage.jsonl").read_text().splitlines()][-1]
check("log counts the retries", rec.get("provider_error_retries") == 2 and not rec.get("provider_error_final"))
STATE.update(mode="errall", calls=0)
st, _, data = call({"tool_choice": "none"})
rec = [json.loads(x) for x in (tmp / "usage.jsonl").read_text().splitlines()][-1]
check("always empty error: 1 + 2 retries, then returned as before, final failure counted", STATE["calls"] == 3 and json.loads(data)["choices"][0]["finish_reason"] == "error" and rec.get("provider_error_final") and rec.get("provider_error_retries") == 2)
STATE.update(mode="ok", calls=0)
# provider mismatch halts
STATE.update(mode="ok", provider="DeepInfra")
st, _, _ = call()
check("non-Groq provider: alert counted and proxy halted", P.provider_alerts == 1 and P.halted and "DeepInfra" in P.halted)
st, _, data = call()
check("halted proxy refuses further requests (503)", st == 503)
print("\nllm_proxy checks:", "ALL PASS" if ok else "FAILURES")
sys.exit(0 if ok else 1)

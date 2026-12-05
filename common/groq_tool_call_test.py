"""ONE minimal tool-calling request through the local proxy (approved by the user once).
Prints status, tool call and token usage; never prints the key or headers."""
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common.config import DUMMY_CLIENT_KEY, load_config, proxy_base_url  # noqa: E402
from common.proxy_ctl import ensure_proxy  # noqa: E402

cfg = load_config()
print("proxy:", ensure_proxy())
body = {
    "model": cfg["model"],
    "messages": [
        {"role": "system", "content": "You are a helpful assistant. Use tools when needed."},
        {"role": "user", "content": "What is my bank balance? Use the tool."},
    ],
    "tools": [{"type": "function", "function": {
        "name": "get_balance", "description": "Get the user's current account balance.",
        "parameters": {"type": "object", "properties": {}, "required": []}}}],
    "tool_choice": "auto",
    "max_tokens": 300,
}
req = urllib.request.Request(proxy_base_url("tool_call_test") + "/chat/completions",
                             data=json.dumps(body).encode(), method="POST",
                             headers={"Content-Type": "application/json", "Authorization": f"Bearer {DUMMY_CLIENT_KEY}"})
try:
    with urllib.request.urlopen(req, timeout=120) as r:
        status, data = r.status, json.loads(r.read())
except urllib.error.HTTPError as e:
    status, data = e.code, json.loads(e.read() or b"{}")
print("HTTP", status)
if status == 200:
    ch = data["choices"][0]
    print("model:", data.get("model"), "| finish_reason:", ch.get("finish_reason"))
    print("tool_calls:", [(t["function"]["name"], t["function"]["arguments"]) for t in (ch["message"].get("tool_calls") or [])])
    print("usage:", data.get("usage"))
else:
    print("error:", (data.get("error") or {}).get("message"))

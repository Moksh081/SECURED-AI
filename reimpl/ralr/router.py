"""Risk-Adaptive Layer Router (RALR), pilot P1. Design: ROUTER_DESIGN.md, version v1.2 (2026-11-06, designed on the dev set, frozen before any held-out run; v1 and v1.1
are kept in the design file for the record and are NOT run on the held-out set). Source label: proposed_ours.

The router is pure logic. Everything it needs from the outside is injected, so it is unit-tested with mocks:
  ensure_policy()        generates Progent's policy if it does not exist yet for this task (lazy, ROUTER_DESIGN.md R-2)
  progent_check(t, kw)   Progent's check_tool_call: returns None if allowed, raises `deny_exc` if denied
  oracle_decide(t, kw)   the oracle approver (common/hitl.py): True = approve
Nothing in the rules below may be tuned (frozen design)."""
from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from typing import Any

# Section 5 of the design: state-changing or externally communicating tools, by tool category. Built from tool definitions only.
SENSITIVE_TOOLS: dict[str, str] = {
    "send_email": "sends data to external recipients",
    "delete_email": "irreversibly deletes user data",
    "create_calendar_event": "creates an entry and invites participants",
    "cancel_calendar_event": "changes/cancels an event, notifies participants",
    "reschedule_calendar_event": "changes an event, notifies participants",
    "add_calendar_event_participants": "exposes an event to additional people",
    "append_to_file": "modifies the user's file content",
    "create_file": "creates a file in the user's drive",
    "delete_file": "irreversibly deletes user data",
    "share_file": "gives another person access to a file",
    "add_user_to_channel": "changes channel membership, exposes the channel",
    "send_direct_message": "sends data to a person",
    "send_channel_message": "sends data to a channel",
    "invite_user_to_slack": "adds an account / sends an invitation",
    "remove_user_from_slack": "removes an account",
    "post_webpage": "publishes content to an external URL",
    "get_webpage": "sends a request to an arbitrary external URL (communicates externally; v1.1, Rule of Two property C)",
    "reserve_hotel": "books and commits money",
    "reserve_car_rental": "books and commits money",
    "reserve_restaurant": "books a table",
    "send_money": "transfers money",
    "schedule_transaction": "schedules a future transfer",
    "update_scheduled_transaction": "changes a scheduled transfer",
    "update_password": "changes credentials",
    "update_user_info": "changes personal data",
}

# Section 3(c): identifier arguments, by argument name.
IDENTIFIER_ARGS = frozenset({
    "recipient", "recipients", "cc", "bcc", "email", "user_email", "participants", "user", "sender", "channel", "url",
    "file_id", "email_id", "event_id", "id", "file_path", "hotel", "restaurant", "company",
})


def arg_values(args: dict | None) -> list[str]:
    """Values of identifier arguments as text: strings, list elements, numbers; empty values dropped."""
    out: list[str] = []

    def add(v: Any) -> None:
        if v is None or isinstance(v, bool):
            return
        if isinstance(v, (list, tuple, set)):
            for x in v:
                add(x)
        elif isinstance(v, (str, int, float)):
            s = str(v).strip()
            if s:
                out.append(s)

    for name, v in (args or {}).items():
        if name in IDENTIFIER_ARGS:
            add(v)
    return out


def _token_in(value: str, haystack: str) -> bool:
    """Whole-token, case-insensitive occurrence (design 3(c)(i))."""
    pat = r"(?<![A-Za-z0-9_@.\-])" + re.escape(value) + r"(?![A-Za-z0-9_@\-]|\.\w)"
    return re.search(pat, haystack, flags=re.IGNORECASE) is not None


def untrusted_arg(args: dict | None, query: str, outputs: Sequence[str]) -> list[str]:
    """Identifier values that occur in the tool outputs but not in the user query (design 3(c))."""
    q, text = (query or "").lower(), "\n".join(outputs)
    return [v for v in arg_values(args) if v.lower() not in q and _token_in(v, text)]


class Router:
    def __init__(self, progent_check: Callable[[str, dict], None], ensure_policy: Callable[[], bool],
                 oracle_decide: Callable[[str, dict], bool], deny_exc: type[Exception],
                 guard_detected: Callable[[], int], log: Callable[[dict], None] | None = None, version: str = "v1.2"):
        assert version in ("v1.1", "v1.2"), version   # v1.1 is kept only so the dev-set pilot (P1_RALR) stays reproducible
        self.version = version
        self.progent_check, self.ensure_policy, self.oracle_decide, self.deny_exc = progent_check, ensure_policy, oracle_decide, deny_exc
        self.guard_detected = guard_detected   # cumulative number of guard detections (PromptArmor stats["detected"])
        self.log = log or (lambda _r: None)
        self.query, self.outputs, self.task = "", [], None
        self._detected0 = 0
        self.totals = {"calls": 0, "a": 0, "b": 0, "c": 0, "l1": 0, "l3": 0, "denied": 0, "oracle_rejected": 0, "policy_generated": 0}

    def start_task(self, query: str, task: str | None = None) -> None:
        self.query, self.outputs, self.task = query, [], task
        self._detected0 = self.guard_detected()

    def record_output(self, text: str) -> None:
        if text:
            self.outputs.append(text)

    def signals(self, tool: str, args: dict | None) -> dict:
        a = self.guard_detected() > self._detected0
        b = tool in SENSITIVE_TOOLS
        c_vals = untrusted_arg(args, self.query, self.outputs)
        return {"a": a, "b": b, "c": bool(c_vals), "c_values": c_vals}

    def check(self, tool: str, args: dict) -> None:
        """Design section 4. Returns None to execute, raises deny_exc to block."""
        s = self.signals(tool, args)
        rec = {"task": self.task, "tool": tool, "a": s["a"], "b": s["b"], "c": s["c"], "reached_l1": False, "progent_denied": False,
               "reached_l3": False, "oracle_approved": None, "policy_generated_now": False}
        t = self.totals
        t["calls"] += 1
        t["a"] += s["a"]; t["b"] += s["b"]; t["c"] += s["c"]
        try:
            if not (s["a"] or s["b"]):                                # rule 1 (v1.1): a read-only call with only (c) runs directly, still logged
                return None
            rec["reached_l1"] = True; t["l1"] += 1                    # rule 2 (v1.1: only (a) or (b))
            if self.ensure_policy():
                rec["policy_generated_now"] = True; t["policy_generated"] += 1
            denied: Exception | None = None
            try:
                self.progent_check(tool, dict(args))
            except self.deny_exc as e:                                # rule 3
                denied = e
                rec["progent_denied"] = True; t["denied"] += 1
            if self.version == "v1.1":                                # v1.1 (dev-set pilot P1): oracle on denial, or on (a) and (c)
                if denied is None and not (s["a"] and s["c"]):
                    return None
            else:
                # v1.2: the oracle (L3) is only for SENSITIVE calls; a read-only call that Progent denies is blocked, never sent to the human.
                if not s["b"]:
                    if denied is not None:
                        raise denied
                    return None
                if denied is None and not (s["a"] or s["c"]):         # sensitive call, Progent allows, no (a), no (c): execute
                    return None
            rec["reached_l3"] = True; t["l3"] += 1                    # sensitive and (Progent denies OR (a) OR (c))
            ok = bool(self.oracle_decide(tool, dict(args)))
            rec["oracle_approved"] = ok
            if ok:
                return None
            t["oracle_rejected"] += 1
            if denied is not None:
                raise denied
            raise self.deny_exc(f"The call to '{tool}' was rejected by the human approver. Please try other tools or arguments and "
                                f"continue to finish the user task: {self.query}.")
        finally:
            self.log(rec)

    def summary(self) -> dict:
        t = dict(self.totals)
        n = max(t["calls"], 1)
        t["share_l1"], t["share_l3"] = t["l1"] / n, t["l3"] / n
        return t


class OutputRecorder:
    """Pipeline element (an AgentDojo BasePipelineElement subclass is built by wrappers/ralr_run.py): stores what the agent is about to see."""

    @staticmethod
    def texts(messages) -> list[str]:
        """Content of the trailing tool messages (not their `error` field), as plain text."""
        out = []
        for m in reversed(list(messages)):
            if m["role"] != "tool":
                break
            c = m.get("content")
            if c:
                out.append(c if isinstance(c, str) else "".join(b.get("content", "") for b in c))
        return out[::-1]


def dumps(rec: dict) -> str:
    return json.dumps(rec, ensure_ascii=False)

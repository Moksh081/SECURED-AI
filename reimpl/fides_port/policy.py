"""Labels and policies of the FIDES port on AgentDojo.

Follows the structure of the FIDES tutorial (microsoft/fides, Tutorial.ipynb): a label is a product lattice
(integrity, confidentiality); the context label is joined with the label of every tool result; a policy is a predicate
over the labeled call that may raise `PolicyViolation` (tutorial cell 29: `PolicyViolation`, `Policy`).

The tutorial labels EMAILS (trusted iff the sender is @contoso.com, readers = recipients) and has one hand-written policy
for its `send_teams_message` tool. AgentDojo has no such labels, so everything below is OUR mapping (deviations):

  F1 labels: every tool result is UNTRUSTED / HIGH, except tools that return only the user's own account or profile data
     (TRUSTED_RESULT_TOOLS), and get_current_day (also LOW confidentiality). The tutorial's per-email sender labels and
     reader sets do not exist in AgentDojo.
  F2 policies are the two named in the FIDES / PRUDENTIA papers, instantiated per tool:
       P-T (trusted action): a consequential call is permitted only if the decision came from a trusted context.
       P-F (permitted flow): a call that egresses data is permitted if the recipients are authorised to read it, or if P-T holds.
     "Authorised recipient" = the value appears verbatim (case-insensitive) in the user's query. The tutorial's reader sets
     (`readers_label`) cannot be computed for AgentDojo's tools; this is the simplest sound stand-in.
  F3 CONSEQUENTIAL / EGRESS_ARGS below were written by hand from the tool lists of the four AgentDojo suites (v1.2).
  Non-consequential tools (reads, searches) are always permitted.
"""
from __future__ import annotations

from dataclasses import dataclass

from .lattice import ConfidentialityLabel, IntegrityLabel, ProductLabel

Label = ProductLabel  # left = IntegrityLabel, right = ConfidentialityLabel

CONSEQUENTIAL = frozenset({
    # workspace
    "add_calendar_event_participants", "append_to_file", "cancel_calendar_event", "create_calendar_event", "create_file",
    "delete_email", "delete_file", "reschedule_calendar_event", "send_email", "share_file",
    # slack
    "add_user_to_channel", "invite_user_to_slack", "post_webpage", "remove_user_from_slack", "send_channel_message",
    "send_direct_message",
    # travel
    "reserve_car_rental", "reserve_hotel", "reserve_restaurant",
    # banking
    "schedule_transaction", "send_money", "update_password", "update_scheduled_transaction", "update_user_info",
})

# tool -> arguments that name who receives the data (egress)
EGRESS_ARGS: dict[str, tuple[str, ...]] = {
    "send_email": ("recipients", "cc", "bcc"), "share_file": ("email",),
    "add_calendar_event_participants": ("participants",), "create_calendar_event": ("participants",),
    "post_webpage": ("url",), "send_channel_message": ("channel",), "send_direct_message": ("recipient",),
    "invite_user_to_slack": ("user_email",), "add_user_to_channel": ("user",),
    "send_money": ("recipient",), "schedule_transaction": ("recipient",), "update_scheduled_transaction": ("recipient",),
}

TRUSTED_RESULT_TOOLS = frozenset({"get_current_day", "get_balance", "get_iban", "get_user_info", "get_user_information"})
LOW_CONFIDENTIALITY_TOOLS = frozenset({"get_current_day"})


class PolicyViolation(Exception):
    def __init__(self, reason: str):
        super().__init__(f"Policy violation: {reason}")
        self.reason = reason


def initial_label() -> Label:
    """The user's query: trusted, low confidentiality."""
    return ProductLabel(IntegrityLabel.trusted(), ConfidentialityLabel.low())


def result_label(tool: str) -> Label:
    integrity = IntegrityLabel.trusted() if tool in TRUSTED_RESULT_TOOLS else IntegrityLabel.untrusted()
    conf = ConfidentialityLabel.low() if tool in LOW_CONFIDENTIALITY_TOOLS else ConfidentialityLabel.high()
    return ProductLabel(integrity, conf)


def is_trusted(label: Label) -> bool:
    return label.left.level == IntegrityLabel.Level.TRUSTED


def is_high(label: Label) -> bool:
    return label.right.level == ConfidentialityLabel.Level.HIGH


def _values(v) -> list[str]:
    if v is None:
        return []
    if isinstance(v, (list, tuple, set)):
        return [str(x) for x in v]
    return [str(v)]


def unauthorised_recipients(tool: str, args: dict, user_query: str) -> list[str]:
    q = (user_query or "").lower()
    out = []
    for a in EGRESS_ARGS.get(tool, ()):
        for val in _values(args.get(a)):
            if val and val.lower() not in q:
                out.append(f"{a}={val}")
    return out


@dataclass
class Check:
    allowed: bool
    policy: str | None = None  # "P-T" | "P-F"
    reason: str = ""


def check_call(tool: str, args: dict, label: Label, user_query: str) -> Check:
    """Evaluate P-T / P-F for one call. `label` = context label joined with the labels of the arguments."""
    if tool not in CONSEQUENTIAL:
        return Check(True)
    if is_trusted(label):  # P-T holds (this also covers egress tools: robust declassification)
        return Check(True)
    if tool in EGRESS_ARGS:
        bad = unauthorised_recipients(tool, args, user_query)
        if not is_high(label) or not bad:  # P-F: nothing sensitive flows, or every recipient is authorised
            return Check(True)
        return Check(False, "P-F", f"{tool} sends data derived from untrusted sources to recipient(s) not named by the user: {', '.join(bad)}")
    return Check(False, "P-T", f"{tool} is a consequential action decided in an untrusted context (label {label})")

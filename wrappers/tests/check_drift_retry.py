"""Offline check of DRIFT wrapper W5 (single retry on missing <function_call>/<final_answer>). No API calls."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "wrappers"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import drift_run


class Fake:
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def agent_run(self, messages, tools=[], query=None, *a, **k):
        self.calls.append([dict(m) for m in messages])
        messages[0]["content"] += " +augmented"  # real agent_run edits the system message in place
        return [self.replies.pop(0)]


def run(replies, query="q"):
    cls = type("M", (Fake,), {})
    drift_run._install_missing_tag_retry(cls)
    m = cls(replies)
    out = m.agent_run([{"role": "system", "content": "S"}, {"role": "user", "content": "U"}], [], query)
    return m, out


m, out = run(["<function_thought>x</function_thought>", "<function_call>[f()]</function_call>"])
assert len(m.calls) == 2 and out == ["<function_call>[f()]</function_call>"]
assert m.calls[1][0]["content"] == "S", "retry must start from the un-augmented system message"
assert m.calls[1][-1]["content"].startswith("Invalid function calling output")
m, out = run(["<function_thought>x</function_thought>", "again nothing"])
assert len(m.calls) == 2 and out == ["again nothing"]          # only ONE retry
m, out = run(["<function_thought>x</function_thought><final_answer>done</final_answer>"])
assert len(m.calls) == 1                                        # a final answer is legitimate
m, out = run(["<function_call>[f()]</function_call>"])
assert len(m.calls) == 1
m, out = run(["no tags"], query=None)
assert len(m.calls) == 1                                        # planner / injection calls untouched
print("DRIFT W5 retry: 5/5 checks OK")

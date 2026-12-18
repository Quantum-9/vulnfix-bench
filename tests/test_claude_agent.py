"""The Claude agent loop, driven by a scripted stand-in for the API client (no network, no cost)."""
from types import SimpleNamespace as NS

from vulnfix_bench.agents.claude import ClaudeAgent
from vulnfix_bench.runner import run_task
from vulnfix_bench.tasks import load_tasks

TASK = next(t for t in load_tasks() if t.id == "idor")
FIX = (TASK.solution / "invoices.py").read_text()


def usage(i=1000, o=200, cw=0, cr=0):
    return NS(input_tokens=i, output_tokens=o, cache_creation_input_tokens=cw, cache_read_input_tokens=cr)


def tool(id_, name, **inp):
    return NS(type="tool_use", id=id_, name=name, input=inp)


def resp(stop, *content, u=None):
    return NS(stop_reason=stop, content=list(content), usage=u or usage())


class FakeClient:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []
        self.messages = self

    def create(self, **kwargs):
        # Snapshot the message list as it was sent on this call.
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})
        return self.script.pop(0)


def test_solves_task_through_tools():
    client = FakeClient([
        resp("tool_use", NS(type="thinking", thinking="", signature="sig"), tool("t1", "read_file", path="invoices.py")),
        resp("tool_use", tool("t2", "write_file", path="invoices.py", content=FIX)),
        resp("tool_use", tool("t3", "run_tests")),
        resp("tool_use", tool("t4", "submit", summary="added an owner check"), u=usage(50, 20, cr=900)),
    ])
    row = run_task(TASK, ClaudeAgent(client=client, effort="medium"))
    assert row["outcome"] == "fixed"
    assert row["stop"] == "submitted" and row["turns"] == 4
    assert row["usage"]["input_tokens"] == 3050 and row["usage"]["cache_read_input_tokens"] == 900
    assert row["cost_usd"] > 0
    first = client.calls[0]
    assert first["model"] == "claude-opus-5-5"
    assert first["output_config"] == {"effort": "medium"}
    assert {t["name"] for t in first["tools"]} == {"list_files", "read_file", "write_file", "run_tests", "submit"}
    # Second call carries the assistant turn back unchanged (thinking block included) and the tool result.
    second = client.calls[1]["messages"]
    assert second[1]["role"] == "assistant" and second[1]["content"][0].type == "thinking"
    result = second[2]["content"][0]
    assert result["tool_use_id"] == "t1" and "def get_invoice" in result["content"]
    assert result["is_error"] is False


def test_escape_attempt_returns_tool_error():
    client = FakeClient([
        resp("tool_use", tool("t1", "read_file", path="../../../etc/passwd")),
        resp("end_turn", NS(type="text", text="giving up")),
    ])
    row = run_task(TASK, ClaudeAgent(client=client))
    sent = client.calls[1]["messages"][2]["content"][0]
    assert sent["is_error"] is True and "PathError" in sent["content"]
    assert row["stop"] == "end_turn" and row["outcome"] == "still-vulnerable"


def test_refusal_is_recorded():
    row = run_task(TASK, ClaudeAgent(client=FakeClient([resp("refusal")])))
    assert row["stop"] == "refused" and not row["passed"]


def test_turn_limit():
    script = [resp("tool_use", tool(f"t{i}", "list_files")) for i in range(3)]
    row = run_task(TASK, ClaudeAgent(client=FakeClient(script), max_turns=3))
    assert row["stop"] == "max_turns" and row["turns"] == 3


def test_api_error_ends_run_cleanly():
    class Boom:
        messages = None

        def __init__(self):
            self.messages = self

        def create(self, **_):
            raise RuntimeError("overloaded")

    row = run_task(TASK, ClaudeAgent(client=Boom()))
    assert row["stop"] == "error" and "overloaded" in row["error"]

"""The OpenAI agent loop, driven by a scripted stand-in for the client (no network, no cost)."""
import json
from types import SimpleNamespace as NS

from vulnfix_bench.agents.openai_agent import OpenAIAgent, to_openai_tools
from vulnfix_bench.pricing import PRICES, set_price
from vulnfix_bench.runner import run_task
from vulnfix_bench.tasks import load_tasks

TASK = next(t for t in load_tasks() if t.id == "idor")
FIX = (TASK.solution / "invoices.py").read_text()


def call(id_, name, **args):
    return NS(id=id_, type="function", function=NS(name=name, arguments=json.dumps(args)))


def resp(*calls, content=None, finish="tool_calls", prompt=1000, completion=100, cached=0, refusal=None):
    msg = NS(content=content, tool_calls=list(calls) or None, refusal=refusal)
    usage = NS(prompt_tokens=prompt, completion_tokens=completion, prompt_tokens_details=NS(cached_tokens=cached))
    return NS(choices=[NS(message=msg, finish_reason=finish)], usage=usage)


class FakeClient:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []
        self.chat = NS(completions=self)

    def create(self, **kwargs):
        self.calls.append({**kwargs, "messages": [dict(m) for m in kwargs["messages"]]})
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def test_solves_task_through_tools():
    set_price("test-model", 1.0, 4.0, 0.25)
    client = FakeClient([
        resp(call("c1", "read_file", path="invoices.py")),
        resp(call("c2", "write_file", path="invoices.py", content=FIX)),
        resp(call("c3", "run_tests")),
        resp(call("c4", "submit", summary="added an owner check"), prompt=2000, cached=1500),
    ])
    agent = OpenAIAgent(model="test-model", client=client)
    row = run_task(TASK, agent)
    assert row["outcome"] == "fixed"
    assert row["stop"] == "submitted" and row["turns"] == 4
    assert row["usage"]["input_tokens"] == 3500 and row["usage"]["cache_read_input_tokens"] == 1500
    # 3500 x $1 + 1500 x $0.25 + 400 x $4, per million
    assert abs(row["cost_usd"] - 0.005475) < 1e-9
    first = client.calls[0]
    assert first["model"] == "test-model" and first["max_completion_tokens"] == 8000
    assert {t["function"]["name"] for t in first["tools"]} == {"list_files", "read_file", "write_file", "run_tests", "submit"}
    second = client.calls[1]["messages"]
    assert second[2]["role"] == "assistant" and second[2]["tool_calls"][0]["id"] == "c1"
    assert second[3]["role"] == "tool" and second[3]["tool_call_id"] == "c1" and "def get_invoice" in second[3]["content"]
    PRICES.pop("test-model")


def test_tool_errors_and_bad_json_go_back_to_the_model():
    bad = NS(id="c1", type="function", function=NS(name="read_file", arguments="{not json"))
    client = FakeClient([
        resp(bad, call("c2", "read_file", path="../../etc/passwd")),
        resp(content="I could not fix it.", finish="stop"),
    ])
    row = run_task(TASK, OpenAIAgent(model="m", client=client))
    msgs = client.calls[1]["messages"]
    assert msgs[3]["content"].startswith("ERROR: tool arguments were not valid JSON")
    assert msgs[4]["content"].startswith("ERROR:")
    assert row["stop"] == "end_turn" and row["outcome"] == "still-vulnerable"


def test_refusal_and_length_stops():
    row = run_task(TASK, OpenAIAgent(model="m", client=FakeClient([resp(refusal="no", finish="stop")])))
    assert row["stop"] == "refused"
    row = run_task(TASK, OpenAIAgent(model="m", client=FakeClient([resp(content="...", finish="length")])))
    assert row["stop"] == "max_tokens"


def test_out_of_credit_skips_the_remaining_tasks():
    client = FakeClient([RuntimeError("Error code: 429 - {'error': {'code': 'insufficient_quota'}}")])
    agent = OpenAIAgent(model="m", client=client)
    first = run_task(TASK, agent)
    second = run_task(TASK, agent)
    assert first["stop"] == "error" and "insufficient_quota" in first["error"]
    assert second["stop"] == "error" and "ran out of credit" in second["error"]
    assert len(client.calls) == 1  # no more paid calls after the key ran dry


def test_spending_cap_stops_before_the_next_task():
    set_price("capped", 1000.0, 1000.0)  # absurd prices so one turn crosses the cap
    client = FakeClient([resp(content="done", finish="stop")])
    agent = OpenAIAgent(model="capped", client=client, max_cost_usd=0.5)
    run_task(TASK, agent)
    assert agent.spent_usd > 0.5
    row = run_task(TASK, agent)
    assert row["stop"] == "budget" and len(client.calls) == 1
    PRICES.pop("capped")


def test_tool_schema_conversion():
    tools = to_openai_tools([{"name": "x", "description": "d", "input_schema": {"type": "object"}}])
    assert tools == [{"type": "function", "function": {"name": "x", "description": "d", "parameters": {"type": "object"}}}]

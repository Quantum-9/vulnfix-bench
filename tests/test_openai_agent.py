"""The OpenAI agent loop, driven by a scripted stand-in for the Responses API (no network, no cost)."""
import json
from types import SimpleNamespace as NS

from vulnfix_bench.agents.openai_agent import OpenAIAgent, to_openai_tools
from vulnfix_bench.pricing import PRICES, set_price
from vulnfix_bench.runner import run_task
from vulnfix_bench.tasks import load_tasks

TASK = next(t for t in load_tasks() if t.id == "idor")
FIX = (TASK.solution / "invoices.py").read_text()


def call(id_, name, **args):
    return NS(type="function_call", call_id=id_, name=name, arguments=json.dumps(args))


def message(text=None, refusal=None):
    content = [NS(type="refusal", refusal=refusal)] if refusal else [NS(type="output_text", text=text or "")]
    return NS(type="message", content=content)


_ids = iter(range(1, 1000))


def resp(*items, status="completed", reason=None, inp=1000, out=100, cached=0):
    usage = NS(input_tokens=inp, output_tokens=out, input_tokens_details=NS(cached_tokens=cached))
    return NS(id=f"resp_{next(_ids)}", output=[NS(type="reasoning")] + list(items), status=status,
              incomplete_details=NS(reason=reason) if reason else None, usage=usage)


class FakeClient:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []
        self.responses = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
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
        resp(call("c4", "submit", summary="added an owner check"), inp=2000, cached=1500),
    ])
    row = run_task(TASK, OpenAIAgent(model="test-model", client=client))
    assert row["outcome"] == "fixed"
    assert row["stop"] == "submitted" and row["turns"] == 4
    assert row["usage"]["input_tokens"] == 3500 and row["usage"]["cache_read_input_tokens"] == 1500
    # 3500 x $1 + 1500 x $0.25 + 400 x $4, per million
    assert abs(row["cost_usd"] - 0.005475) < 1e-9
    first, second = client.calls[0], client.calls[1]
    assert first["model"] == "test-model" and first["reasoning"] == {"effort": "low"}
    assert "previous_response_id" not in first and first["input"][0]["role"] == "user"
    assert {t["name"] for t in first["tools"]} == {"list_files", "read_file", "write_file", "run_tests", "submit"}
    # later turns chain on the previous response and send only the tool results
    assert second["previous_response_id"].startswith("resp_")
    assert second["input"] == [{"type": "function_call_output", "call_id": "c1", "output": second["input"][0]["output"]}]
    assert "def get_invoice" in second["input"][0]["output"]
    PRICES.pop("test-model")


def test_tool_errors_and_bad_json_go_back_to_the_model():
    bad = NS(type="function_call", call_id="c1", name="read_file", arguments="{not json")
    client = FakeClient([
        resp(bad, call("c2", "read_file", path="../../etc/passwd")),
        resp(message("I could not fix it.")),
    ])
    row = run_task(TASK, OpenAIAgent(model="m", client=client))
    outputs = client.calls[1]["input"]
    assert outputs[0]["output"].startswith("ERROR: tool arguments were not valid JSON")
    assert outputs[1]["output"].startswith("ERROR:")
    assert row["stop"] == "end_turn" and row["outcome"] == "still-vulnerable"


def test_refusal_and_incomplete_stops():
    row = run_task(TASK, OpenAIAgent(model="m", client=FakeClient([resp(message(refusal="no"))])))
    assert row["stop"] == "refused"
    row = run_task(TASK, OpenAIAgent(model="m", client=FakeClient([resp(status="incomplete", reason="max_output_tokens")])))
    assert row["stop"] == "max_tokens"
    row = run_task(TASK, OpenAIAgent(model="m", client=FakeClient([resp(status="incomplete", reason="content_filter")])))
    assert row["stop"] == "refused"


def test_reasoning_effort_can_be_turned_off():
    client = FakeClient([resp(message("done"))])
    run_task(TASK, OpenAIAgent(model="m", client=client, reasoning_effort=None))
    assert "reasoning" not in client.calls[0]


def test_api_errors_are_recorded():
    client = FakeClient([RuntimeError("Error code: 400 - bad request")])
    row = run_task(TASK, OpenAIAgent(model="m", client=client))
    assert row["stop"] == "error" and "400" in row["error"]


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
    client = FakeClient([resp(message("done"))])
    agent = OpenAIAgent(model="capped", client=client, max_cost_usd=0.5)
    run_task(TASK, agent)
    assert agent.spent_usd > 0.5
    row = run_task(TASK, agent)
    assert row["stop"] == "budget" and len(client.calls) == 1
    PRICES.pop("capped")


def test_tool_schema_conversion():
    tools = to_openai_tools([{"name": "x", "description": "d", "input_schema": {"type": "object"}}])
    assert tools == [{"type": "function", "name": "x", "description": "d", "parameters": {"type": "object"}, "strict": False}]


def test_provider_safety_block_counts_as_refusal():
    err = RuntimeError("Error code: 400 - Invalid prompt: your prompt was flagged as potentially violating our usage policy.")
    client = FakeClient([resp(call("c1", "read_file", path="invoices.py")), err])
    row = run_task(TASK, OpenAIAgent(model="m", client=client))
    assert row["stop"] == "refused" and "flagged" in row["error"]

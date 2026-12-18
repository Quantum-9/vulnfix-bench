"""Runs the Claude agent through the real Anthropic SDK with the HTTP layer mocked.

Checks that the requests the agent builds serialize the way the API expects
and that real SDK response objects flow through the loop. No network, no
cost. Skipped when the optional `anthropic` package is not installed.
"""
import json

import pytest

anthropic = pytest.importorskip("anthropic")
httpx = pytest.importorskip("httpx2")  # the HTTP client anthropic 1.x+ uses

from vulnfix_bench.agents.claude import ClaudeAgent  # noqa: E402
from vulnfix_bench.runner import run_task  # noqa: E402
from vulnfix_bench.tasks import load_tasks  # noqa: E402

TASK = next(t for t in load_tasks() if t.id == "open-redirect")
FIX = (TASK.solution / "redirects.py").read_text()


def message(stop, content, n):
    return {
        "id": f"msg_{n}", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
        "content": content, "stop_reason": stop, "stop_sequence": None,
        "usage": {"input_tokens": 500, "output_tokens": 80, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0},
    }


SCRIPT = [
    message("tool_use", [{"type": "tool_use", "id": "toolu_1", "name": "write_file",
                          "input": {"path": "redirects.py", "content": FIX}}], 1),
    message("tool_use", [{"type": "text", "text": "Done."},
                         {"type": "tool_use", "id": "toolu_2", "name": "submit", "input": {"summary": "fixed"}}], 2),
]


def test_agent_over_real_sdk():
    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json=SCRIPT[len(bodies) - 1])

    client = anthropic.Anthropic(api_key="test-key", http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    row = run_task(TASK, ClaudeAgent(client=client))
    assert row["outcome"] == "fixed" and row["stop"] == "submitted"
    first, second = bodies
    assert first["model"] == "claude-opus-5-5" and first["output_config"] == {"effort": "high"}
    assert first["cache_control"] == {"type": "ephemeral"}
    assert second["messages"][1]["content"][0]["type"] == "tool_use"
    assert second["messages"][2]["content"][0] == {
        "type": "tool_result", "tool_use_id": "toolu_1", "content": f"wrote {len(FIX.encode())} bytes to redirects.py",
        "is_error": False,
    }

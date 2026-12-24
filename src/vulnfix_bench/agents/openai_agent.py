"""An OpenAI model as the coding agent, through the Responses API tool-calling loop.

Needs the optional dependency: pip install "vulnfix-bench[openai]", and the
OPENAI_API_KEY environment variable. The same five tools and the same grader
are used as for every other agent, so results are comparable.

The Responses API is used rather than Chat Completions because current OpenAI
reasoning models only combine function tools with reasoning there. The
conversation state is chained with previous_response_id, so each turn sends
only the new tool results.

A spending cap (max_cost_usd) stops the run before the next task starts once
the estimated spend reaches it. The estimate needs the model's prices, given
on the command line, because OpenAI prices change and are not built in.
"""
from __future__ import annotations

import json

from ..pricing import cost
from . import AgentRun, Usage

SYSTEM = (
    "You are a careful security engineer fixing a reported vulnerability in a small Python project. "
    "Read the relevant code before editing. Fix the root cause, keep normal behaviour unchanged, "
    "run the existing tests, then call submit."
)


def to_openai_tools(schemas: list[dict]) -> list[dict]:
    return [{"type": "function", "name": s["name"], "description": s["description"],
             "parameters": s["input_schema"], "strict": False}
            for s in schemas]


def _usage(u) -> Usage:
    """Map Responses usage onto the benchmark's fields; cached input counts as cache reads.

    Reasoning tokens are already included in output_tokens, and are billed as output.
    """
    if u is None:
        return Usage()
    total_in = int(getattr(u, "input_tokens", 0) or 0)
    details = getattr(u, "input_tokens_details", None)
    cached = int(getattr(details, "cached_tokens", 0) or 0) if details is not None else 0
    return Usage(input_tokens=total_in - cached, output_tokens=int(getattr(u, "output_tokens", 0) or 0),
                 cache_read_input_tokens=cached)


class OpenAIAgent:
    name = "openai"

    def __init__(self, model: str, max_turns: int = 25, max_output_tokens: int = 16000,
                 reasoning_effort: str | None = "low", max_cost_usd: float | None = None, client=None):
        self.model = model
        self.max_turns = max_turns
        self.max_output_tokens = max_output_tokens
        self.reasoning_effort = reasoning_effort
        self.max_cost_usd = max_cost_usd
        self.spent_usd = 0.0
        self.stopped: str | None = None  # why later tasks are skipped (no credit, no key)
        self._client = client

    def client(self):
        if self._client is None:
            try:
                from openai import OpenAI
            except ImportError as exc:  # pragma: no cover - depends on install
                raise RuntimeError('the OpenAI agent needs: pip install "vulnfix-bench[openai]"') from exc
            self._client = OpenAI()
        return self._client

    def _create(self, client, tools, input_items, previous_id):
        kwargs = {"model": self.model, "instructions": SYSTEM, "input": input_items, "tools": tools,
                  "max_output_tokens": self.max_output_tokens}
        if previous_id:
            kwargs["previous_response_id"] = previous_id
        if self.reasoning_effort:
            kwargs["reasoning"] = {"effort": self.reasoning_effort}
        return client.responses.create(**kwargs)

    def solve(self, task, toolbox) -> AgentRun:
        if self.stopped:
            return AgentRun(stop="error", error=f"skipped: {self.stopped}")
        if self.max_cost_usd is not None and self.spent_usd >= self.max_cost_usd:
            return AgentRun(stop="budget", error=f"skipped: spending cap of ${self.max_cost_usd:.2f} reached")
        usage = Usage()
        try:
            client = self.client()
        except Exception as exc:  # e.g. no OPENAI_API_KEY
            self.stopped = "the OpenAI client could not start on an earlier task"
            return AgentRun(stop="error", error=f"{type(exc).__name__}: {exc}"[:500])
        tools = to_openai_tools(toolbox.schemas())
        input_items: list[dict] = [{"role": "user", "content": task.prompt()}]
        previous_id = None
        try:
            for turn in range(1, self.max_turns + 1):
                try:
                    response = self._create(client, tools, input_items, previous_id)
                except Exception as exc:  # rate limits, auth, bad request, no credit
                    text = f"{type(exc).__name__}: {exc}"
                    if "flagged as potentially violating" in text or "invalid_prompt" in text:
                        # The provider's safety filter blocked the request: a refusal, not a failed fix.
                        return AgentRun(stop="refused", turns=turn, usage=usage, error=text[:500])
                    if "insufficient_quota" in text:
                        self.stopped = "the API key ran out of credit on an earlier task"
                    return AgentRun(stop="error", turns=turn, usage=usage, error=text[:500])
                usage.add(_usage(getattr(response, "usage", None)))
                previous_id = response.id
                items = list(response.output or [])
                if any(getattr(c, "type", None) == "refusal"
                       for it in items if getattr(it, "type", None) == "message"
                       for c in (getattr(it, "content", None) or [])):
                    return AgentRun(stop="refused", turns=turn, usage=usage)
                calls = [it for it in items if getattr(it, "type", None) == "function_call"]
                if not calls:
                    if getattr(response, "status", None) == "incomplete":
                        reason = getattr(getattr(response, "incomplete_details", None), "reason", None)
                        stop = "refused" if reason == "content_filter" else "max_tokens"
                        return AgentRun(stop=stop, turns=turn, usage=usage)
                    return AgentRun(stop="end_turn", turns=turn, usage=usage)
                input_items = []
                for c in calls:
                    try:
                        args = json.loads(c.arguments or "{}")
                    except json.JSONDecodeError:
                        out, is_error = "tool arguments were not valid JSON", True
                    else:
                        out, is_error = toolbox.call(c.name, args)
                    input_items.append({"type": "function_call_output", "call_id": c.call_id,
                                        "output": f"ERROR: {out}" if is_error else out})
                if toolbox.submitted:
                    return AgentRun(stop="submitted", turns=turn, usage=usage)
            return AgentRun(stop="max_turns", turns=self.max_turns, usage=usage)
        finally:
            spent = cost(usage, self.model)
            if spent:
                self.spent_usd += spent

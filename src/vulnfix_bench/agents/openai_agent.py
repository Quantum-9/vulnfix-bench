"""An OpenAI model as the coding agent, through the Chat Completions tool-calling loop.

Needs the optional dependency: pip install "vulnfix-bench[openai]", and the
OPENAI_API_KEY environment variable. The same five tools and the same grader
are used as for every other agent, so results are comparable.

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
    return [{"type": "function",
             "function": {"name": s["name"], "description": s["description"], "parameters": s["input_schema"]}}
            for s in schemas]


def _usage(u) -> Usage:
    """Map OpenAI usage onto the benchmark's fields; cached prompt tokens count as cache reads."""
    if u is None:
        return Usage()
    prompt = int(getattr(u, "prompt_tokens", 0) or 0)
    details = getattr(u, "prompt_tokens_details", None)
    cached = int(getattr(details, "cached_tokens", 0) or 0) if details is not None else 0
    return Usage(input_tokens=prompt - cached, output_tokens=int(getattr(u, "completion_tokens", 0) or 0),
                 cache_read_input_tokens=cached)


class OpenAIAgent:
    name = "openai"

    def __init__(self, model: str, max_turns: int = 25, max_completion_tokens: int = 8000,
                 max_cost_usd: float | None = None, client=None):
        self.model = model
        self.max_turns = max_turns
        self.max_completion_tokens = max_completion_tokens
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
        messages: list[dict] = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": task.prompt()}]
        try:
            for turn in range(1, self.max_turns + 1):
                try:
                    response = client.chat.completions.create(
                        model=self.model, messages=messages, tools=tools,
                        max_completion_tokens=self.max_completion_tokens,
                    )
                except Exception as exc:  # rate limits, auth, network, no credit
                    text = f"{type(exc).__name__}: {exc}"
                    if "insufficient_quota" in text:
                        self.stopped = "the API key ran out of credit on an earlier task"
                    return AgentRun(stop="error", turns=turn, usage=usage, error=text[:500])
                usage.add(_usage(getattr(response, "usage", None)))
                choice = response.choices[0]
                msg = choice.message
                if getattr(msg, "refusal", None):
                    return AgentRun(stop="refused", turns=turn, usage=usage)
                calls = list(getattr(msg, "tool_calls", None) or [])
                assistant: dict = {"role": "assistant", "content": msg.content}
                if calls:
                    assistant["tool_calls"] = [
                        {"id": c.id, "type": "function",
                         "function": {"name": c.function.name, "arguments": c.function.arguments}}
                        for c in calls]
                messages.append(assistant)
                if not calls:
                    stop = {"stop": "end_turn", "length": "max_tokens", "content_filter": "refused"}.get(
                        choice.finish_reason, choice.finish_reason or "end_turn")
                    return AgentRun(stop=stop, turns=turn, usage=usage)
                for c in calls:
                    try:
                        args = json.loads(c.function.arguments or "{}")
                    except json.JSONDecodeError:
                        out, is_error = "tool arguments were not valid JSON", True
                    else:
                        out, is_error = toolbox.call(c.function.name, args)
                    messages.append({"role": "tool", "tool_call_id": c.id,
                                     "content": f"ERROR: {out}" if is_error else out})
                if toolbox.submitted:
                    return AgentRun(stop="submitted", turns=turn, usage=usage)
            return AgentRun(stop="max_turns", turns=self.max_turns, usage=usage)
        finally:
            spent = cost(usage, self.model)
            if spent:
                self.spent_usd += spent

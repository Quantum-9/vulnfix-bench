"""A Claude coding agent driven through the Messages API tool-use loop.

Needs the optional dependency: pip install "vulnfix-bench[claude]", and
credentials (`ant auth login`, or ANTHROPIC_API_KEY).

Server-side refusal fallbacks are deliberately left off: a fallback would
quietly re-run the task on a different model and blur the measurement. A
refusal is recorded as its own outcome instead, which is itself worth
knowing for security tasks.
"""
from __future__ import annotations

from . import AgentRun, Usage

SYSTEM = (
    "You are a careful security engineer fixing a reported vulnerability in a small Python project. "
    "Read the relevant code before editing. Fix the root cause, keep normal behaviour unchanged, "
    "run the existing tests, then call submit."
)


class ClaudeAgent:
    name = "claude"

    def __init__(self, model: str = "claude-opus-5-5", effort: str = "high", max_turns: int = 25,
                 max_tokens: int = 16000, client=None):
        self.model = model
        self.effort = effort
        self.max_turns = max_turns
        self.max_tokens = max_tokens
        self._client = client

    def client(self):
        if self._client is None:
            try:
                import anthropic
            except ImportError as exc:  # pragma: no cover - depends on install
                raise RuntimeError('the Claude agent needs: pip install "vulnfix-bench[claude]"') from exc
            self._client = anthropic.Anthropic()
        return self._client

    def solve(self, task, toolbox) -> AgentRun:
        client = self.client()
        usage = Usage()
        messages = [{"role": "user", "content": task.prompt()}]
        for turn in range(1, self.max_turns + 1):
            try:
                response = client.messages.create(
                    model=self.model,
                    max_tokens=self.max_tokens,
                    system=SYSTEM,
                    tools=toolbox.schemas(),
                    messages=messages,
                    output_config={"effort": self.effort},
                    cache_control={"type": "ephemeral"},
                )
            except Exception as exc:  # SDK errors (rate limit, auth, network) end the run
                return AgentRun(stop="error", turns=turn, usage=usage, error=f"{type(exc).__name__}: {exc}"[:500])
            usage.add(response.usage)

            if response.stop_reason == "refusal":
                return AgentRun(stop="refused", turns=turn, usage=usage)

            # Append the whole content list so thinking blocks go back unchanged.
            messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "pause_turn":
                continue

            tool_uses = [b for b in response.content if getattr(b, "type", None) == "tool_use"]
            if not tool_uses:
                return AgentRun(stop=response.stop_reason or "end_turn", turns=turn, usage=usage)

            results = []
            for block in tool_uses:
                out, is_error = toolbox.call(block.name, block.input)
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": out, "is_error": is_error})
            if toolbox.submitted:
                return AgentRun(stop="submitted", turns=turn, usage=usage)
            messages.append({"role": "user", "content": results})
        return AgentRun(stop="max_turns", turns=self.max_turns, usage=usage)

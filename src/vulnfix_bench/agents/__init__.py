"""Agents that try to fix a task. Each returns an AgentRun."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0

    def add(self, other) -> None:
        for name in self.__dataclass_fields__:
            setattr(self, name, getattr(self, name) + int(getattr(other, name, 0) or 0))


@dataclass
class AgentRun:
    stop: str  # submitted | end_turn | max_turns | refused | max_tokens | error | budget | done
    turns: int = 0
    usage: Usage = field(default_factory=Usage)
    error: str = ""


def make_agent(name: str, **kwargs):
    if name == "noop":
        from .baselines import NoopAgent

        return NoopAgent()
    if name == "reference":
        from .baselines import ReferenceAgent

        return ReferenceAgent()
    if name == "claude":
        from .claude import ClaudeAgent

        return ClaudeAgent(**kwargs)
    if name == "openai":
        from .openai_agent import OpenAIAgent

        return OpenAIAgent(**kwargs)
    raise ValueError(f"unknown agent {name!r}; choose noop, reference, claude or openai")

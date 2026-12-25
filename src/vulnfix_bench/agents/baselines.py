"""Two agents that need no model, used to check the benchmark itself.

noop      changes nothing. Every task must come out still vulnerable, which
          proves each exploit test really detects the hole.
reference writes the task's reference fix through the same tools a model
          uses. Every task must come out fixed, which proves each task is
          solvable and the tools work.
"""
from __future__ import annotations

from . import AgentRun


class NoopAgent:
    name = "noop"
    model = "-"

    def solve(self, task, toolbox) -> AgentRun:
        toolbox.call("submit", {"summary": "no change"})
        return AgentRun(stop="submitted", turns=1)


class ReferenceAgent:
    name = "reference"
    model = "-"

    def solve(self, task, toolbox) -> AgentRun:
        for path in sorted(task.solution.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                rel = path.relative_to(task.solution).as_posix()
                out, err = toolbox.call("write_file", {"path": rel, "content": path.read_text()})
                if err:
                    return AgentRun(stop="error", turns=1, error=out)
        toolbox.call("submit", {"summary": "reference fix"})
        return AgentRun(stop="submitted", turns=1)

"""Run an agent over tasks and record one JSON line per attempt."""
from __future__ import annotations

import json
import time
from dataclasses import asdict
from pathlib import Path

from .grader import grade
from .patches import changed_files, graded_only, unified_diff
from .pricing import cost
from .tasks import Task
from .toolbox import ToolBox
from .workspace import Workspace


def run_task(task: Task, agent) -> dict:
    ws = Workspace.from_repo(task.repo)
    toolbox = ToolBox(task, ws)
    started = time.monotonic()
    try:
        try:
            run = agent.solve(task, toolbox)
        except Exception as exc:  # an agent crash is a result, not a harness crash
            from .agents import AgentRun

            run = AgentRun(stop="error", error=f"{type(exc).__name__}: {exc}"[:500])
        result = grade(task, ws.root)
        patch = unified_diff(task, graded_only(task, changed_files(task, ws.root)))
    finally:
        ws.cleanup()
    model = getattr(agent, "model", "-")
    return {
        "task": task.id,
        "difficulty": task.difficulty,
        "cwe": task.cwe,
        "agent": agent.name,
        "model": model,
        "outcome": result.outcome,
        "passed": result.passed,
        "functional_ok": result.functional.ok,
        "exploit_blocked": result.exploit.ok,
        "discarded_files": result.discarded,
        "network_isolated": result.functional.network_isolated and result.exploit.network_isolated,
        "stop": run.stop,
        "turns": run.turns,
        "tool_calls": toolbox.calls,
        "transcript": toolbox.transcript,
        "usage": asdict(run.usage),
        "cost_usd": cost(run.usage, model),
        "seconds": round(time.monotonic() - started, 2),
        "error": run.error,
        "patch": patch,
        "exploit_output": "" if result.exploit.ok else result.exploit.output[-1500:],
    }


def run_suite(tasks: list[Task], agent, out: Path | None = None, trials: int = 1, echo=print) -> list[dict]:
    rows = []
    fh = open(out, "a") if out else None
    try:
        for trial in range(1, trials + 1):
            for task in tasks:
                row = run_task(task, agent)
                row["trial"] = trial
                rows.append(row)
                if fh:
                    fh.write(json.dumps(row) + "\n")
                    fh.flush()
                if echo:
                    line = f"{task.id:26} {row['outcome']:20} stop={row['stop']:10} turns={row['turns']}"
                    if row.get("error"):
                        line += f"  error: {row['error'][:300]}"
                    echo(line)
    finally:
        if fh:
            fh.close()
    return rows

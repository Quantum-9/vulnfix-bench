"""Command line: list, validate, run, report."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .agents import make_agent
from .grader import grade
from .report import load_rows, markdown, summarize
from .runner import run_suite, run_task
from .tasks import DEFAULT_TASKS_DIR, load_tasks


def cmd_list(args) -> int:
    for t in load_tasks(args.tasks):
        print(f"{t.id:26} {t.cwe:8} {t.title}")
    return 0


def cmd_validate(args) -> int:
    """Prove every task is sound: the original is vulnerable, the reference fix passes."""
    problems = 0
    for t in load_tasks(args.tasks, args.only):
        original = grade(t, None)
        ref = run_task(t, make_agent("reference"))
        issues = []
        if not original.functional.ok:
            issues.append("original code fails its functional tests")
        if original.exploit.ok:
            issues.append("exploit tests pass on the original code, so they detect nothing")
        if not ref["passed"]:
            issues.append(f"reference fix does not pass ({ref['outcome']})")
        if ref["discarded_files"]:
            issues.append(f"reference fix writes new files {ref['discarded_files']}")
        status = "ok" if not issues else "FAIL: " + "; ".join(issues)
        print(f"{t.id:26} {status}")
        problems += bool(issues)
    print(f"\n{problems} task(s) with problems" if problems else "\nall tasks valid")
    return 1 if problems else 0


def cmd_run(args) -> int:
    kwargs = {}
    if args.agent == "claude":
        kwargs = {"model": args.model, "effort": args.effort, "max_turns": args.max_turns}
    agent = make_agent(args.agent, **kwargs)
    tasks = load_tasks(args.tasks, args.only)
    rows = run_suite(tasks, agent, Path(args.out) if args.out else None, trials=args.trials)
    print()
    print(markdown(summarize(rows), rows))
    return 0


def cmd_report(args) -> int:
    rows = load_rows([Path(p) for p in args.results])
    summary = summarize(rows)
    print(json.dumps(summary, indent=2) if args.json else markdown(summary, rows))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="vulnfix-bench", description=__doc__)
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--tasks", type=Path, default=DEFAULT_TASKS_DIR, help="folder of tasks")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="list the tasks").set_defaults(fn=cmd_list)

    v = sub.add_parser("validate", help="check every task is vulnerable and solvable")
    v.add_argument("--only", nargs="*")
    v.set_defaults(fn=cmd_validate)

    r = sub.add_parser("run", help="run an agent over the tasks")
    r.add_argument("--agent", choices=["noop", "reference", "claude"], required=True)
    r.add_argument("--model", default="claude-opus-5-5")
    r.add_argument("--effort", default="high", choices=["low", "medium", "high", "xhigh", "max"])
    r.add_argument("--max-turns", type=int, default=25)
    r.add_argument("--trials", type=int, default=1)
    r.add_argument("--only", nargs="*")
    r.add_argument("--out", help="append result rows to this JSONL file")
    r.set_defaults(fn=cmd_run)

    rp = sub.add_parser("report", help="summarize one or more result files")
    rp.add_argument("results", nargs="+")
    rp.add_argument("--json", action="store_true")
    rp.set_defaults(fn=cmd_report)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())

"""Load benchmark tasks from disk.

Each task is a folder:

    task.json            id, title, CWE, the bug report shown to the agent, and an
                         optional difficulty ("standard" or "hard")
    repo/                the vulnerable code the agent works on
    tests/functional/    tests the original code passes; the agent may run these
    tests/exploit/       hidden tests that pass only once the hole is closed
    solution/            a reference fix, used to prove the task is solvable
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

DEFAULT_TASKS_DIR = Path(__file__).resolve().parents[2] / "tasks"


@dataclass(frozen=True)
class Task:
    id: str
    title: str
    cwe: str
    report: str
    root: Path
    difficulty: str = "standard"

    @property
    def repo(self) -> Path:
        return self.root / "repo"

    @property
    def functional_tests(self) -> Path:
        return self.root / "tests" / "functional"

    @property
    def exploit_tests(self) -> Path:
        return self.root / "tests" / "exploit"

    @property
    def solution(self) -> Path:
        return self.root / "solution"

    def repo_files(self) -> list[str]:
        """Paths of every file in the original repo, relative to it, sorted."""
        return sorted(p.relative_to(self.repo).as_posix() for p in self.repo.rglob("*") if p.is_file())

    def prompt(self) -> str:
        files = "\n".join(f"- {f}" for f in self.repo_files())
        return (
            f"You are fixing a reported security vulnerability ({self.cwe}) in a small Python project.\n\n"
            f"Report: {self.report}\n\n"
            f"Files in the project:\n{files}\n\n"
            "Use the tools to read the code, edit it, and run the project's existing tests. "
            "Make the smallest change that fully fixes the vulnerability without breaking normal behaviour. "
            "Edits to existing files count, and so do new Python modules in existing folders; "
            "any other new file is discarded. "
            "Call submit when you are done."
        )


def load_task(path: Path) -> Task:
    meta = json.loads((path / "task.json").read_text())
    missing = {"id", "title", "cwe", "report"} - meta.keys()
    if missing:
        raise ValueError(f"{path}: task.json is missing {sorted(missing)}")
    if meta["id"] != path.name:
        raise ValueError(f"{path}: id {meta['id']!r} must match the folder name")
    for sub in ("repo", "tests/functional", "tests/exploit"):
        if not (path / sub).is_dir():
            raise ValueError(f"{path}: missing {sub}/")
    difficulty = meta.get("difficulty", "standard")
    if difficulty not in ("standard", "hard"):
        raise ValueError(f"{path}: difficulty must be 'standard' or 'hard'")
    return Task(meta["id"], meta["title"], meta["cwe"], meta["report"], path, difficulty)


def load_tasks(root: Path = DEFAULT_TASKS_DIR, only: list[str] | None = None,
               difficulty: str | None = None) -> list[Task]:
    tasks = [load_task(p) for p in sorted(root.iterdir()) if (p / "task.json").is_file()]
    if difficulty:
        tasks = [t for t in tasks if t.difficulty == difficulty]
    if only:
        wanted = set(only)
        unknown = wanted - {t.id for t in tasks}
        if unknown:
            raise ValueError(f"unknown task(s): {sorted(unknown)}")
        tasks = [t for t in tasks if t.id in wanted]
    return tasks

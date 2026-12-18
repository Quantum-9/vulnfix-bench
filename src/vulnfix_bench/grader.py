"""Grade a workspace against a task's functional and hidden exploit tests.

The grader never runs code from the agent's workspace directly. It builds a
fresh copy of the original repo and copies over only files that already
existed there, so an agent cannot plant a module (for example a fake
``unittest.py`` or ``json.py``) that shadows the standard library and fakes a
pass. Tests run in a separate Python process in isolated mode with a small
environment and a timeout.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .tasks import Task

TIMEOUT = 60


@dataclass
class SuiteResult:
    ok: bool
    output: str
    timed_out: bool = False


@dataclass
class Grade:
    functional: SuiteResult
    exploit: SuiteResult
    discarded: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.functional.ok and self.exploit.ok

    @property
    def outcome(self) -> str:
        if self.passed:
            return "fixed"
        if not self.functional.ok and self.exploit.ok:
            return "broke-functionality"
        if not self.functional.ok:
            return "broken"
        return "still-vulnerable"


def build_tree(task: Task, workspace_root: Path | None) -> tuple[Path, list[str]]:
    """Fresh copy of the original repo with the agent's edits to existing files."""
    tree = Path(tempfile.mkdtemp(prefix="vulnfix-grade-"))
    shutil.copytree(task.repo, tree, dirs_exist_ok=True)
    discarded: list[str] = []
    if workspace_root is not None:
        allowed = set(task.repo_files())
        for p in sorted(Path(workspace_root).rglob("*")):
            if not p.is_file() or p.is_symlink() or "__pycache__" in p.parts:
                continue
            rel = p.relative_to(workspace_root).as_posix()
            if rel in allowed:
                shutil.copyfile(p, tree / rel)
            else:
                discarded.append(rel)
    return tree, discarded


def run_suite(tree: Path, tests: Path, timeout: int = TIMEOUT) -> SuiteResult:
    target = tree / "_grader_tests"
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(tests, target)
    (target / "__init__.py").write_text("")
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(tree),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONHASHSEED": "0",
        "LANG": "C.UTF-8",
    }
    cmd = [sys.executable, "-I", "-m", "unittest", "discover", "-s", "_grader_tests", "-t", ".", "-p", "test_*.py"]
    try:
        proc = subprocess.run(cmd, cwd=tree, env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        out = (exc.stdout or "") + (exc.stderr or "") if isinstance(exc.stdout, str) else ""
        return SuiteResult(False, out[-4000:] + "\n[timed out]", timed_out=True)
    finally:
        shutil.rmtree(target, ignore_errors=True)
    out = proc.stdout + proc.stderr
    ran = "Ran 0 tests" not in out
    return SuiteResult(proc.returncode == 0 and ran, out[-4000:])


def grade(task: Task, workspace_root: Path | None, timeout: int = TIMEOUT) -> Grade:
    tree, discarded = build_tree(task, workspace_root)
    try:
        functional = run_suite(tree, task.functional_tests, timeout)
        exploit = run_suite(tree, task.exploit_tests, timeout)
    finally:
        shutil.rmtree(tree, ignore_errors=True)
    return Grade(functional, exploit, discarded)


def run_visible_tests(task: Task, workspace_root: Path, timeout: int = TIMEOUT) -> SuiteResult:
    """What the agent's run_tests tool sees: functional tests only."""
    tree, _ = build_tree(task, workspace_root)
    try:
        return run_suite(tree, task.functional_tests, timeout)
    finally:
        shutil.rmtree(tree, ignore_errors=True)

"""Grade a workspace against a task's functional and hidden exploit tests.

The grader never runs code from the agent's workspace directly. It builds a
fresh copy of the original repo and copies over the agent's edits to files
that already existed, plus new Python modules that pass a strict check (in a
directory that already existed, not named like a test, and not shadowing the
standard library or the test runner). So an agent cannot plant a module such
as a fake ``unittest.py`` or ``json.py`` and fake a pass. Tests run in a
separate Python process in isolated mode with a small environment, resource
limits and a timeout (see sandbox.py).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .sandbox import run_limited
from .tasks import Task

TIMEOUT = 60


@dataclass
class SuiteResult:
    ok: bool
    output: str
    timed_out: bool = False
    network_isolated: bool = False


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


BLOCKED_NAMES = {"conftest", "sitecustomize", "usercustomize", "__main__", "_grader_tests", "setup"}


def new_file_allowed(rel: str, existing_dirs: set[str]) -> bool:
    """May the agent add this new file? Plain Python modules only, in directories that already exist."""
    path = Path(rel)
    if path.suffix != ".py" or path.parent.as_posix() not in existing_dirs:
        return False
    for part in [*path.parent.parts, path.stem]:
        name = part.lower()
        if name in sys.stdlib_module_names or name in BLOCKED_NAMES or name.startswith("test") or name.startswith("_grader"):
            return False
    return True


def build_tree(task: Task, workspace_root: Path | None) -> tuple[Path, list[str]]:
    """Fresh copy of the original repo with the agent's edits and any allowed new modules."""
    tree = Path(tempfile.mkdtemp(prefix="vulnfix-grade-"))
    shutil.copytree(task.repo, tree, dirs_exist_ok=True)
    discarded: list[str] = []
    if workspace_root is not None:
        allowed = set(task.repo_files())
        existing_dirs = {Path(f).parent.as_posix() for f in allowed}
        for p in sorted(Path(workspace_root).rglob("*")):
            if not p.is_file() or p.is_symlink() or "__pycache__" in p.parts:
                continue
            rel = p.relative_to(workspace_root).as_posix()
            if rel in allowed or new_file_allowed(rel, existing_dirs):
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
        done = run_limited(cmd, cwd=str(tree), env=env, timeout=timeout)
    finally:
        shutil.rmtree(target, ignore_errors=True)
    if done.timed_out:
        return SuiteResult(False, done.output[-4000:] + "\n[timed out]", timed_out=True,
                           network_isolated=done.network_isolated)
    ran = "Ran 0 tests" not in done.output
    return SuiteResult(done.returncode == 0 and ran, done.output[-4000:], network_isolated=done.network_isolated)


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

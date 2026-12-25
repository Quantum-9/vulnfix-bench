"""Turn an attempt into a patch that a reviewer (or a judge model) can read.

A patch here is the set of files an attempt changed, with their final text,
plus a unified diff against the task's original repo. New runs record the
diff in each result row (``patch``). Older result files only have the
transcript, so ``from_transcript`` rebuilds the final files by replaying the
successful ``write_file`` calls in order. Transcripts clip long inputs, so a
row whose writes were clipped can't be rebuilt and is skipped.
"""
from __future__ import annotations

import difflib
import re
from pathlib import Path

from .tasks import Task

_CLIPPED = re.compile(r"\.\.\. \[\d+ chars\]$")


def changed_files(task: Task, root: Path) -> dict[str, str]:
    """Files under ``root`` that differ from the task's original repo, or are new."""
    out: dict[str, str] = {}
    for p in sorted(Path(root).rglob("*")):
        if not p.is_file() or p.is_symlink() or "__pycache__" in p.parts:
            continue
        rel = p.relative_to(root).as_posix()
        text = p.read_text(errors="replace")
        orig = task.repo / rel
        if not orig.is_file() or orig.read_text(errors="replace") != text:
            out[rel] = text
    return out


def graded_only(task: Task, files: dict[str, str]) -> dict[str, str]:
    """Drop files the grader would discard, and files left identical to the original."""
    from .grader import new_file_allowed

    existing = set(task.repo_files())
    dirs = {Path(f).parent.as_posix() for f in existing}
    out = {}
    for rel, text in files.items():
        if rel in existing:
            if (task.repo / rel).read_text(errors="replace") != text:
                out[rel] = text
        elif new_file_allowed(rel, dirs):
            out[rel] = text
    return out


def unified_diff(task: Task, files: dict[str, str]) -> str:
    chunks = []
    for rel in sorted(files):
        orig = task.repo / rel
        before = orig.read_text(errors="replace").splitlines(keepends=True) if orig.is_file() else []
        after = files[rel].splitlines(keepends=True)
        if after and not after[-1].endswith("\n"):
            after[-1] += "\n"
        chunks.extend(difflib.unified_diff(before, after, f"a/{rel}" if before else "/dev/null", f"b/{rel}"))
    return "".join(chunks)


def from_transcript(row: dict) -> dict[str, str] | None:
    """Final text of every file the attempt wrote, or None if a write was clipped."""
    files: dict[str, str] = {}
    for step in row.get("transcript") or []:
        if step.get("tool") != "write_file" or step.get("is_error"):
            continue
        args = step.get("input") or {}
        path, content = args.get("path"), args.get("content")
        if not isinstance(path, str) or not isinstance(content, str):
            continue
        if _CLIPPED.search(content):
            return None
        files[path.removeprefix("./")] = content
    return files

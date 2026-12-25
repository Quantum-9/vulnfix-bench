"""The judge's patch set and labels: well formed, consistent with the rubric, and faithful to the tasks."""
import json
import shutil
import tempfile
from pathlib import Path

import pytest

from vulnfix_bench.grader import grade
from vulnfix_bench.patches import apply_diff, unified_diff
from vulnfix_bench.tasks import load_tasks

DIR = Path(__file__).resolve().parents[1] / "evals" / "judge"
TASKS = {t.id: t for t in load_tasks()}
PATCHES = [json.loads(line) for line in (DIR / "patches.jsonl").read_text().splitlines()]
LABELS = {r["id"]: r for r in map(json.loads, (DIR / "labels.jsonl").read_text().splitlines())}


def test_every_patch_has_one_label():
    assert len(PATCHES) == len({p["id"] for p in PATCHES}) == len(LABELS)
    assert {p["id"] for p in PATCHES} == set(LABELS)


def test_verdicts_follow_the_rubric_rule():
    for label in LABELS.values():
        scores = (label["root_cause"], label["completeness"], label["change"])
        assert all(s in (0, 1, 2) for s in scores)
        expected = "accept" if scores == (2, 2, 2) else "reject" if 0 in scores else "revise"
        assert label["verdict"] == expected, label["id"]
        assert label["reason"]


def test_splits_are_by_task():
    by_task = {}
    for p in PATCHES:
        by_task.setdefault(p["task"], set()).add(p["split"])
    assert all(len(s) == 1 for s in by_task.values())
    assert {p["split"] for p in PATCHES} == {"dev", "test"}


def test_every_diff_applies_and_round_trips():
    for p in PATCHES:
        task = TASKS[p["task"]]
        files = apply_diff(task, p["diff"])
        assert files, p["id"]
        assert unified_diff(task, files) == p["diff"], p["id"]


@pytest.mark.parametrize("p", PATCHES, ids=lambda p: p["id"])
def test_recorded_test_outcome_matches_a_fresh_grade(p):
    """Crafted and reference patches pass every hidden test; model patches grade as they did in their run."""
    task = TASKS[p["task"]]
    ws = Path(tempfile.mkdtemp())
    try:
        shutil.copytree(task.repo, ws, dirs_exist_ok=True)
        for rel, text in apply_diff(task, p["diff"]).items():
            (ws / rel).write_text(text)
        assert grade(task, ws).outcome == p["tests"]
        if p["source"] != "model":
            assert p["tests"] == "fixed"
    finally:
        shutil.rmtree(ws, ignore_errors=True)

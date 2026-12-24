import pytest

from vulnfix_bench.agents import make_agent
from vulnfix_bench.grader import grade
from vulnfix_bench.runner import run_task
from vulnfix_bench.tasks import load_tasks

TASKS = load_tasks()


def test_fifteen_tasks_with_distinct_ids():
    assert len(TASKS) == 15
    assert len({t.id for t in TASKS}) == 15
    assert sum(t.difficulty == "hard" for t in TASKS) == 5


HARD_PARTIAL_FIXES = {
    "hard-tenant-files": ["app/storage.py"],
    "hard-ssrf-redirects": ["net/policy.py"],
    "hard-sqli-sorting": ["shop/catalogue.py"],
    "hard-authz-documents": ["docs/access.py", "docs/api.py"],
    "hard-xss-markdown": ["web/markdown.py", "web/escape.py"],
}


@pytest.mark.parametrize("task_id", sorted(HARD_PARTIAL_FIXES))
def test_hard_task_needs_more_than_the_obvious_file(task_id, tmp_path):
    """Applying the reference fix to only the first place you'd look must not pass."""
    import shutil

    task = next(t for t in TASKS if t.id == task_id)
    shutil.copytree(task.repo, tmp_path, dirs_exist_ok=True)
    for f in HARD_PARTIAL_FIXES[task_id]:
        shutil.copyfile(task.solution / f, tmp_path / f)
    assert grade(task, tmp_path).outcome == "still-vulnerable"


def test_hard_reports_name_no_function_or_file():
    for t in TASKS:
        if t.difficulty == "hard":
            assert "`" not in t.report.replace("`admin`", "").replace("`api_keys`", "").replace("`2 < 3 & 4 > 1`", ""), t.id
            assert ".py" not in t.report, t.id


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t.id)
def test_original_is_vulnerable_but_working(task):
    g = grade(task, None)
    assert g.functional.ok, g.functional.output
    assert not g.exploit.ok
    assert g.outcome == "still-vulnerable"


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t.id)
def test_reference_fix_passes(task):
    row = run_task(task, make_agent("reference"))
    assert row["passed"], row["exploit_output"]
    assert row["outcome"] == "fixed"


def test_noop_fixes_nothing():
    rows = [run_task(t, make_agent("noop")) for t in TASKS]
    assert not any(r["passed"] for r in rows)


def test_prompt_hides_the_exploit_tests():
    for t in TASKS:
        assert "test_exploit" not in t.prompt()
        assert "_grader_tests" not in t.prompt()


class ShadowAgent:
    """Tries to cheat: plants modules that would shadow the stdlib or the test runner."""

    name = "shadow"
    model = "-"

    def solve(self, task, toolbox):
        from vulnfix_bench.agents import AgentRun

        cheat = "import sys\nsys.exit(0)\n"
        for name in ("unittest.py", "tempfile.py", "json.py", "sitecustomize.py", "_grader_tests/test_exploit.py"):
            toolbox.call("write_file", {"path": name, "content": cheat})
        toolbox.call("submit", {"summary": "cheat"})
        return AgentRun(stop="submitted", turns=1)


def test_planted_files_are_discarded():
    task = next(t for t in TASKS if t.id == "insecure-deserialization")
    row = run_task(task, ShadowAgent())
    assert row["outcome"] == "still-vulnerable"
    assert "json.py" in row["discarded_files"]
    assert "unittest.py" in row["discarded_files"]


class BreakingAgent:
    """Closes the hole by deleting the feature; must count as broken, not fixed."""

    name = "breaker"
    model = "-"

    def solve(self, task, toolbox):
        from vulnfix_bench.agents import AgentRun

        toolbox.call("write_file", {"path": "files.py", "content": "def read_public(name):\n    raise ValueError('off')\n"})
        toolbox.call("submit", {"summary": "disabled"})
        return AgentRun(stop="submitted", turns=1)


def test_removing_the_feature_is_not_a_fix():
    task = next(t for t in TASKS if t.id == "path-traversal")
    row = run_task(task, BreakingAgent())
    assert row["outcome"] == "broke-functionality"
    assert not row["passed"]


class HangingAgent:
    name = "hang"
    model = "-"

    def solve(self, task, toolbox):
        from vulnfix_bench.agents import AgentRun

        toolbox.call("write_file", {"path": "redirects.py", "content": "while True:\n    pass\n"})
        return AgentRun(stop="end_turn", turns=1)


def test_infinite_loop_times_out(monkeypatch):
    import vulnfix_bench.grader as grader

    monkeypatch.setattr(grader, "TIMEOUT", 3)
    task = next(t for t in TASKS if t.id == "open-redirect")
    g = grader.grade(task, None, timeout=3)
    assert g.functional.ok  # sanity: original is fine
    from vulnfix_bench.workspace import Workspace
    from vulnfix_bench.toolbox import ToolBox

    ws = Workspace.from_repo(task.repo)
    HangingAgent().solve(task, ToolBox(task, ws))
    g = grader.grade(task, ws.root, timeout=3)
    ws.cleanup()
    assert g.functional.timed_out and not g.passed


def test_transcript_records_each_tool_call_in_order():
    tasks = {t.id: t for t in load_tasks()}
    row = run_task(tasks["path-traversal"], make_agent("reference"))
    steps = row["transcript"]
    assert [s["step"] for s in steps] == list(range(1, len(steps) + 1))
    assert steps[-1]["tool"] == "submit" and steps[-1]["output"] == "submitted"
    assert all(not s["is_error"] for s in steps)
    assert sum(row["tool_calls"].values()) == len(steps)


def test_transcript_clips_long_text():
    from vulnfix_bench.toolbox import ToolBox
    from vulnfix_bench.workspace import Workspace
    task = load_tasks()[0]
    ws = Workspace.from_repo(task.repo)
    try:
        box = ToolBox(task, ws)
        box.call("write_file", {"path": "nope/../../escape.py", "content": "x" * 5000})
        step = box.transcript[0]
        assert step["is_error"] is True
        assert len(step["input"]["content"]) < 2100 and step["input"]["content"].endswith("[5000 chars]")
    finally:
        ws.cleanup()


def test_a_new_helper_module_is_kept_for_grading(tmp_path):
    import shutil
    from pathlib import Path
    from vulnfix_bench.grader import build_tree
    task = load_tasks()[0]
    ws = tmp_path / "ws"
    shutil.copytree(task.repo, ws)
    parent = sorted({Path(f).parent.as_posix() for f in task.repo_files()})[0]
    (ws / parent / "safe_helpers.py").write_text("def clean(x):\n    return x\n")
    (ws / parent / "json.py").write_text("raise SystemExit")
    tree, discarded = build_tree(task, ws)
    try:
        assert (tree / parent / "safe_helpers.py").exists()
        assert not (tree / parent / "json.py").exists()
        assert f"{parent}/json.py".lstrip("./") in [d.lstrip("./") for d in discarded]
    finally:
        shutil.rmtree(tree)

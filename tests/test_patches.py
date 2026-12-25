"""Patches: recorded in each result row, and rebuilt from older transcripts."""
import json

from vulnfix_bench.agents import make_agent
from vulnfix_bench.cli import main
from vulnfix_bench.patches import from_transcript, graded_only, unified_diff
from vulnfix_bench.runner import run_task
from vulnfix_bench.tasks import load_tasks


def _task(tid):
    return load_tasks(only=[tid])[0]


def test_reference_run_records_its_diff():
    row = run_task(_task("path-traversal"), make_agent("reference"))
    assert row["patch"].startswith("--- a/files.py\n+++ b/files.py\n")
    noop = run_task(_task("path-traversal"), make_agent("noop"))
    assert noop["patch"] == ""


def test_transcript_replay_keeps_last_successful_write():
    row = {"transcript": [
        {"tool": "write_file", "input": {"path": "./files.py", "content": "first\n"}, "is_error": False},
        {"tool": "write_file", "input": {"path": "../x.py", "content": "nope\n"}, "is_error": True},
        {"tool": "write_file", "input": {"path": "files.py", "content": "second\n"}, "is_error": False},
    ]}
    assert from_transcript(row) == {"files.py": "second\n"}


def test_clipped_write_cannot_be_rebuilt():
    row = {"transcript": [{"tool": "write_file", "is_error": False,
                           "input": {"path": "files.py", "content": "x" * 2000 + "... [2400 chars]"}}]}
    assert from_transcript(row) is None


def test_graded_only_drops_discarded_and_unchanged_files():
    task = _task("path-traversal")
    original = (task.repo / "files.py").read_text()
    files = {"files.py": original, "notes.txt": "hi", "json.py": "x = 1\n", "helpers.py": "y = 2\n"}
    assert graded_only(task, files) == {"helpers.py": "y = 2\n"}
    assert unified_diff(task, {"helpers.py": "y = 2\n"}).startswith("--- /dev/null\n+++ b/helpers.py\n")


def test_patches_command(tmp_path):
    rows = tmp_path / "r.jsonl"
    rows.write_text(json.dumps(run_task(_task("xss"), make_agent("reference"))) + "\n")
    out = tmp_path / "p.jsonl"
    assert main(["patches", str(rows), "--out", str(out)]) == 0
    rec = json.loads(out.read_text())
    assert rec["task"] == "xss" and rec["outcome"] == "fixed" and "+++ b/render.py" in rec["diff"]


def test_reference_agent_ignores_bytecode_left_in_a_solution(tmp_path):
    import shutil
    from vulnfix_bench.tasks import Task

    real = _task("xss")
    root = tmp_path / "xss"
    shutil.copytree(real.root, root)
    cache = root / "solution" / "__pycache__"
    cache.mkdir()
    (cache / "render.cpython-312.pyc").write_bytes(b"\x00\xff\xfe not text")
    task = Task(real.id, real.title, real.cwe, real.report, root, real.difficulty)
    assert run_task(task, make_agent("reference"))["outcome"] == "fixed"

import json

from vulnfix_bench.cli import main
from vulnfix_bench.report import markdown, summarize


def row(task, agent, model, passed, outcome, cost=None, stop="submitted", out=0):
    return {"task": task, "agent": agent, "model": model, "passed": passed, "outcome": outcome,
            "stop": stop, "turns": 4, "cost_usd": cost, "usage": {"output_tokens": out}}


ROWS = [
    row("a", "claude", "m1", True, "fixed", 0.10, out=100),
    row("b", "claude", "m1", False, "broke-functionality", 0.20, out=200),
    row("a", "claude", "m2", True, "fixed", 0.01),
    row("b", "claude", "m2", True, "fixed", 0.03),
    row("a", "noop", "-", False, "still-vulnerable"),
]


def test_summary_numbers():
    s = {(x["agent"], x["model"]): x for x in summarize(ROWS)}
    m1 = s[("claude", "m1")]
    assert m1["fixed"] == 1 and m1["pass_rate"] == 0.5 and m1["broke_functionality"] == 1
    assert m1["total_cost_usd"] == 0.3 and m1["cost_per_fix_usd"] == 0.3
    assert s[("claude", "m2")]["cost_per_fix_usd"] == 0.02
    assert s[("noop", "-")]["total_cost_usd"] is None


def test_markdown_has_per_task_grid():
    md = markdown(summarize(ROWS), ROWS)
    assert "| a | 1/1 | 1/1 | 0/1 |" in md


def test_cli_report(tmp_path, capsys):
    p = tmp_path / "r.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in ROWS))
    assert main(["report", str(p), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["agent"] == "claude"


def test_cli_validate_passes(capsys):
    assert main(["validate"]) == 0
    assert "all tasks valid" in capsys.readouterr().out


def test_markdown_breaks_down_by_difficulty():
    rows = [dict(r, difficulty="standard") for r in ROWS[:2]] + [
        dict(row("h", "claude", "m1", False, "still-vulnerable"), difficulty="hard")]
    md = markdown(summarize(rows), rows)
    assert "| difficulty | claude (m1) |" in md
    assert "| standard | 1/2 |" in md and "| hard | 0/1 |" in md


def test_no_difficulty_table_for_one_tier():
    assert "| difficulty |" not in markdown(summarize(ROWS), ROWS)

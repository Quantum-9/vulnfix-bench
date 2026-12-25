"""The LLM judge: prompt, answer parsing, retries and cap, and the agreement statistics."""
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from vulnfix_bench.agreement import bootstrap, cohen_kappa, leniency, metrics, self_preference
from vulnfix_bench.judge import INSTRUCTIONS, Judge, build_prompt, parse_answer, rule_verdict
from vulnfix_bench.tasks import load_tasks

ROOT = Path(__file__).resolve().parents[1]
PATCHES = [json.loads(l) for l in (ROOT / "evals/judge/patches.jsonl").read_text().splitlines()]
TASK = load_tasks(only=["sql-injection"])[0]
DIFF = next(p["diff"] for p in PATCHES if p["id"] == "sql-injection/reference")
GOOD = '{"root_cause": 2, "completeness": 2, "change": 2, "verdict": "accept", "reason": "bound parameter"}'


class FakeClient:
    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.calls.append(kwargs)
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        usage = SimpleNamespace(prompt_tokens=1000, completion_tokens=50)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=a))], usage=usage)


class ApiError(Exception):
    def __init__(self, msg, status, retry_after=None):
        super().__init__(msg)
        self.status_code = status
        self.response = SimpleNamespace(headers={"retry-after": retry_after} if retry_after else {})


def test_prompt_has_report_code_and_diff_but_nothing_that_gives_the_answer_away():
    prompt = build_prompt(TASK, DIFF)
    assert TASK.report in prompt and "def find_users" in prompt and DIFF.strip() in prompt
    for leak in ("still-vulnerable", "broke-functionality", "reference fix", "crafted-", "/model-",
                 "exploit test", "hidden test", "gpt-", "label"):
        assert leak not in prompt.lower()


def test_rubric_in_prompt_matches_rubric_document():
    doc = (ROOT / "evals/judge/RUBRIC.md").read_text()
    for phrase in ("a denylist of characters, keywords, prefixes or ranges",
                   "a minor, hard-to-reach gap remains",
                   "new failure modes on ordinary input",
                   "introduces a new weakness or backdoor"):
        assert phrase in INSTRUCTIONS.lower() and phrase in doc.lower()


@pytest.mark.parametrize("text,verdict", [
    (GOOD, "accept"),
    ("Here you go:\n```json\n" + GOOD + "\n```", "accept"),
    ('{"root_cause": 3, "completeness": 2, "change": 2, "verdict": "accept"}', None),
    ('{"root_cause": true, "completeness": 2, "change": 2, "verdict": "accept"}', None),
    ('{"root_cause": 2, "completeness": 2, "change": 2, "verdict": "merge"}', None),
    ("ACCEPT", None),
])
def test_parse_answer(text, verdict):
    assert parse_answer(text).verdict == verdict


def test_rule_verdict():
    assert rule_verdict(2, 2, 2) == "accept"
    assert rule_verdict(2, 1, 2) == "revise"
    assert rule_verdict(1, 0, 2) == "reject"


def test_judge_returns_scores_and_cost():
    client = FakeClient([GOOD])
    j = Judge("m", price_in=1.0, price_out=4.0, client=client).judge(TASK, DIFF)
    assert (j.verdict, j.root_cause, j.reason) == ("accept", 2, "bound parameter")
    assert j.cost_usd == pytest.approx(0.0012)
    assert client.calls[0]["temperature"] == 0 and client.calls[0]["messages"][0]["content"] == INSTRUCTIONS
    assert "reasoning_effort" not in client.calls[0]
    client2 = FakeClient([GOOD])
    Judge("m", reasoning_effort="low", client=client2).judge(TASK, DIFF)
    assert client2.calls[0]["reasoning_effort"] == "low"


def test_drops_temperature_when_the_model_refuses_it():
    client = FakeClient([ApiError("Unsupported value: 'temperature' does not support 0", 400), GOOD])
    assert Judge("m", client=client).judge(TASK, DIFF).verdict == "accept"
    assert "temperature" not in client.calls[1]


def test_retries_rate_limits_then_gives_up_on_a_daily_quota():
    slept = []
    client = FakeClient([ApiError("rate limited", 429, "3"), GOOD])
    assert Judge("m", client=client, sleep=slept.append).judge(TASK, DIFF).verdict == "accept"
    assert slept == [3.0]
    client = FakeClient([ApiError("daily quota", 429, "86400")])
    j = Judge("m", client=client, sleep=slept.append).judge(TASK, DIFF)
    assert j.verdict is None and "daily quota" in j.error


def test_spending_cap_stops_new_calls():
    client = FakeClient([GOOD, GOOD])
    judge = Judge("m", price_in=1000.0, price_out=1000.0, max_cost_usd=0.5, client=client)
    assert judge.judge(TASK, DIFF).verdict == "accept"
    assert judge.judge(TASK, DIFF).error == "spending cap reached"
    assert len(client.calls) == 1


def test_kappa_matches_a_worked_example():
    # 50 items: 20 both yes, 15 both no, 5 / 10 disagreements -> kappa 0.4
    a = ["accept"] * 25 + ["revise"] * 25
    b = ["accept"] * 20 + ["revise"] * 5 + ["accept"] * 10 + ["revise"] * 15
    assert cohen_kappa(a, b, labels=("accept", "revise")) == pytest.approx(0.4)
    assert cohen_kappa(["accept"] * 3, ["accept"] * 3) is None


def _rows(pairs, task="t"):
    return [{"id": str(i), "task": f"{task}{i % 3}", "source": "model", "tests": "fixed",
             "label": l, "judge": j} for i, (l, j) in enumerate(pairs)]


def test_metrics_and_bootstrap():
    rows = _rows([("accept", "accept"), ("revise", "accept"), ("reject", "reject"), ("accept", "revise")])
    m = metrics(rows)
    assert m["exact"] == 0.5 and m["flag_recall"] == 0.5 and m["accept_recall"] == 0.5
    assert m["passing_but_flawed"] == 2 and m["passing_but_flawed_caught"] == 0.5
    lo, hi = bootstrap(rows, lambda rs: metrics(rs)["exact"])
    assert 0 <= lo <= 0.5 <= hi <= 1
    assert bootstrap(rows, lambda rs: metrics(rs)["exact"]) == (lo, hi)  # seeded


def test_self_preference_is_zero_for_identical_judges_and_positive_for_a_partial_one():
    rows = [{"id": str(i), "task": f"t{i}", "label": "revise", "source": "model" if i < 4 else "crafted",
             "a": "accept", "b": "accept"} for i in range(8)]
    own = lambda r: r["source"] == "model"
    assert self_preference(rows, own) == 0
    for r in rows[4:]:
        r["a"] = "revise"  # A goes easy only on its own family's patches
    assert self_preference(rows, own) == 1.0
    assert leniency([{"judge": "accept", "label": "revise"}]) == 1


def test_score_command_on_perfect_judgments(tmp_path):
    labels = [json.loads(l) for l in (ROOT / "evals/judge/labels.jsonl").read_text().splitlines()]
    perfect = tmp_path / "perfect.jsonl"
    perfect.write_text("".join(json.dumps({"id": l["id"], "judge": "oracle", "verdict": l["verdict"],
                                           "root_cause": l["root_cause"], "completeness": l["completeness"],
                                           "change": l["change"]}) + "\n" for l in labels))
    out = subprocess.run([sys.executable, str(ROOT / "evals/judge/score.py"), "score", str(perfect)],
                         capture_output=True, text=True, check=True).stdout
    assert "| oracle | 83 | 100% (100% to 100%) | 1.00 (1.00 to 1.00) |" in out
    bias = subprocess.run([sys.executable, str(ROOT / "evals/judge/score.py"), "bias", str(perfect), str(perfect),
                           "--a-author", "gpt-6.1-terra", "--b-author", "gpt-6-luna"],
                          capture_output=True, text=True, check=True).stdout
    assert "favours its own patches): 0.00" in bias

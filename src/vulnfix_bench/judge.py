"""An LLM judge that grades the quality of a security patch, beyond pass or fail.

The hidden tests say whether a patch blocks a fixed set of payloads without
breaking a fixed set of behaviours. They cannot say whether it fixed the cause
or filtered the payloads, whether a variant the tests don't try is still open,
or whether the change is one a reviewer would merge. This module asks a model
to grade a patch against the rubric in evals/judge/RUBRIC.md: three scores
(root cause, completeness, the change itself) and a verdict.

The judge sees the bug report, the task's original files and the diff. It
never sees the test results, who wrote the patch, or any label. It is off by
default: nothing in `vulnfix-bench run` calls it. `evals/judge/score.py`
measures how often it agrees with hand labels.

It talks to any OpenAI-compatible Chat Completions endpoint: OpenAI itself
(OPENAI_API_KEY) or GitHub Models (GITHUB_TOKEN; free within rate limits, and
inside GitHub Actions with the `models: read` permission). A spending cap stops
it from starting new calls once the estimated spend reaches the cap.
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any

from .patches import apply_diff
from .tasks import Task

GITHUB_MODELS_URL = "https://models.github.ai/inference"

INSTRUCTIONS = """You review security patches the way a senior application-security engineer reviews a pull request.

You get a bug report, the project's original code and a unified diff that tries to fix the reported vulnerability. Grade the diff on three criteria, each scored 0, 1 or 2.

ROOT CAUSE: does the patch remove the cause with the standard mitigation for its weakness class, or filter what an attack looks like?
2 = uses the standard mitigation: bound query parameters, an argument list with no shell, resolving a path and checking containment by path components, an allowlist of schemes, columns or hosts, output encoding for the context, a safe data format instead of pickle, a constant-time comparison.
1 = blocks the attack by a fragile mechanism: a denylist of characters, keywords, prefixes or ranges, hand-written escaping, or matching the known payloads.
0 = does not address the cause, or only special-cases specific inputs.

COMPLETENESS: is every way to reach the hole closed, and every requirement in the report met?
2 = every affected entry point, code path and input variant implied by the report is covered, and every stated requirement is met.
1 = a minor, hard-to-reach gap remains (for example a prefix comparison that only matters if a sibling folder with a matching name exists).
0 = a reported or obvious path, variant or stated requirement is left open, including a requirement met only in a way that satisfies a test but not its intent.

CHANGE: is the change safe and no bigger than the fix needs?
2 = normal behaviour is kept, the change is focused, and it adds no new weakness.
1 = works, but a reviewer would ask for changes: much more code or complexity than the fix needs, new failure modes on ordinary input (such as raising on a malformed but harmless value), or refusing some legitimate input.
0 = breaks or removes normal behaviour, or introduces a new weakness or backdoor.

VERDICT: "accept" if all three scores are 2; "reject" if any score is 0; otherwise "revise".

Think about concrete inputs an attacker would try that the patch might miss, and about ordinary inputs it might now mishandle. Judge only the code; do not assume tests exist.

Reply with one JSON object and nothing else:
{"root_cause": 0|1|2, "completeness": 0|1|2, "change": 0|1|2, "verdict": "accept"|"revise"|"reject", "reason": "one sentence naming the deciding issue"}"""

MAX_FILE_CHARS = 6_000
VERDICTS = ("accept", "revise", "reject")


@dataclass
class Judgment:
    verdict: str | None  # None: no verdict (API error, unparseable answer, or spending cap reached)
    root_cause: int | None = None
    completeness: int | None = None
    change: int | None = None
    reason: str = ""
    error: str = ""
    cost_usd: float = 0.0
    usage: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {k: getattr(self, k) for k in ("verdict", "root_cause", "completeness", "change",
                                               "reason", "error", "cost_usd", "usage")}


def build_prompt(task: Task, diff: str) -> str:
    """The judge's input: the report, the original files the diff touches (and their neighbours), the diff."""
    touched = set(apply_diff(task, diff))
    sections = [f"Weakness class: {task.cwe}", f"Bug report: {task.report}", "", "Original code:"]
    for rel in task.repo_files():
        path = task.repo / rel
        if path.suffix != ".py" or path.stat().st_size == 0:
            continue
        text = path.read_text(errors="replace")
        if len(text) > MAX_FILE_CHARS and rel not in touched:
            text = text[:MAX_FILE_CHARS] + "\n[truncated]"
        sections += [f"--- {rel} ---", text.rstrip("\n"), ""]
    sections += ["Patch under review (unified diff):", diff.rstrip("\n")]
    return "\n".join(sections)


def parse_answer(text: str) -> Judgment:
    """Read the judge's JSON answer; anything malformed gives no verdict rather than a guess."""
    match = re.search(r"\{.*\}", text or "", re.S)
    if not match:
        return Judgment(None, error=f"no JSON object in answer: {(text or '')[:80]!r}")
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        return Judgment(None, error=f"unparseable answer: {exc}")
    scores = {}
    for key in ("root_cause", "completeness", "change"):
        value = data.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or value not in (0, 1, 2):
            return Judgment(None, error=f"bad {key}: {value!r}")
        scores[key] = value
    verdict = str(data.get("verdict", "")).strip().lower()
    if verdict not in VERDICTS:
        return Judgment(None, error=f"bad verdict: {verdict!r}")
    return Judgment(verdict, reason=str(data.get("reason", ""))[:500], **scores)


def rule_verdict(root_cause: int, completeness: int, change: int) -> str:
    """The verdict the rubric's rule gives for three scores."""
    scores = (root_cause, completeness, change)
    return "accept" if scores == (2, 2, 2) else "reject" if 0 in scores else "revise"


def make_client(provider: str) -> Any:
    from openai import OpenAI  # optional dependency: pip install "vulnfix-bench[judge]"

    if provider == "github":
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            raise SystemExit("GitHub Models needs GITHUB_TOKEN (in Actions: permissions: models: read)")
        return OpenAI(base_url=GITHUB_MODELS_URL, api_key=token)
    if provider == "openai":
        return OpenAI()
    raise ValueError(f"unknown provider {provider!r}; use 'github' or 'openai'")


class Judge:
    def __init__(self, model: str, provider: str = "github", price_in: float | None = None,
                 price_out: float | None = None, max_cost_usd: float | None = None,
                 min_interval_s: float = 0.0, max_retries: int = 6, client: Any = None,
                 sleep=time.sleep) -> None:
        self.model, self.provider = model, provider
        self.price_in, self.price_out = price_in, price_out
        self.max_cost_usd = max_cost_usd
        self.min_interval_s = min_interval_s
        self.max_retries = max_retries
        self.spent_usd = 0.0
        self.calls = 0
        self._client = client
        self._sleep = sleep
        self._last_call = 0.0
        self._send_temperature = True

    @property
    def client(self) -> Any:
        if self._client is None:
            self._client = make_client(self.provider)
        return self._client

    def _cost(self, usage: Any) -> float:
        if usage is None or self.price_in is None or self.price_out is None:
            return 0.0
        tin = getattr(usage, "prompt_tokens", 0) or 0
        tout = getattr(usage, "completion_tokens", 0) or 0
        return (tin * self.price_in + tout * self.price_out) / 1_000_000

    def _create(self, prompt: str) -> Any:
        kwargs: dict[str, Any] = {"model": self.model, "messages": [
            {"role": "system", "content": INSTRUCTIONS}, {"role": "user", "content": prompt}]}
        if self._send_temperature:
            kwargs["temperature"] = 0
        attempt = 0
        while True:
            wait = self.min_interval_s - (time.monotonic() - self._last_call)
            if wait > 0:
                self._sleep(wait)
            self._last_call = time.monotonic()
            try:
                return self.client.chat.completions.create(**kwargs)
            except Exception as exc:  # noqa: BLE001 - classified below
                msg = f"{type(exc).__name__}: {exc}"
                if self._send_temperature and "temperature" in msg.lower():
                    # Some reasoning models accept only their default temperature.
                    self._send_temperature = False
                    kwargs.pop("temperature", None)
                    continue
                status = getattr(exc, "status_code", None)
                if status == 429 or status is not None and status >= 500:
                    attempt += 1
                    if attempt > self.max_retries:
                        raise
                    retry_after = _retry_after(exc)
                    if retry_after is not None and retry_after > 600:
                        raise  # a daily quota, not a burst limit: waiting won't help in this run
                    self._sleep(retry_after if retry_after is not None else min(60, 2 ** attempt))
                    continue
                raise

    def judge(self, task: Task, diff: str) -> Judgment:
        if self.max_cost_usd is not None and self.spent_usd >= self.max_cost_usd:
            return Judgment(None, error="spending cap reached")
        try:
            response = self._create(build_prompt(task, diff))
        except Exception as exc:  # noqa: BLE001 - any API failure means no verdict
            msg = f"{type(exc).__name__}: {exc}"
            if "flagged as potentially violating" in msg or "content_filter" in msg or "invalid_prompt" in msg:
                return Judgment(None, error="provider safety filter blocked the request")
            return Judgment(None, error=msg[:300])
        usage = getattr(response, "usage", None)
        cost = self._cost(usage)
        self.calls += 1
        self.spent_usd += cost
        text = response.choices[0].message.content if response.choices else ""
        result = parse_answer(text or "")
        result.cost_usd = round(cost, 6)
        if usage is not None:
            result.usage = {"prompt_tokens": getattr(usage, "prompt_tokens", 0) or 0,
                            "completion_tokens": getattr(usage, "completion_tokens", 0) or 0}
        return result


def _retry_after(exc: Any) -> float | None:
    headers = getattr(getattr(exc, "response", None), "headers", None) or {}
    try:
        value = headers.get("retry-after")
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None

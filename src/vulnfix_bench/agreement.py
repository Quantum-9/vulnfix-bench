"""Agreement between a judge and hand labels, with confidence intervals.

All intervals are 95% percentile bootstraps that resample whole tasks, not
single patches: patches for the same task look alike and tend to be graded
alike, so resampling patches would make the intervals too narrow.
"""
from __future__ import annotations

import random
from collections import Counter, defaultdict
from typing import Callable, Sequence

VERDICTS = ("accept", "revise", "reject")


def cohen_kappa(a: Sequence, b: Sequence, labels: Sequence = VERDICTS, weights: str | None = None) -> float | None:
    """Cohen's kappa for two raters; weights=None (nominal) or "quadratic" (ordinal, labels in order)."""
    n = len(a)
    if n == 0 or n != len(b):
        return None
    k = len(labels)
    idx = {lab: i for i, lab in enumerate(labels)}
    obs = [[0.0] * k for _ in range(k)]
    for x, y in zip(a, b):
        obs[idx[x]][idx[y]] += 1
    rows = [sum(r) for r in obs]
    cols = [sum(obs[i][j] for i in range(k)) for j in range(k)]

    def w(i, j):
        if weights == "quadratic":
            return ((i - j) / (k - 1)) ** 2
        return 0.0 if i == j else 1.0

    observed = sum(w(i, j) * obs[i][j] for i in range(k) for j in range(k)) / n
    expected = sum(w(i, j) * rows[i] * cols[j] for i in range(k) for j in range(k)) / (n * n)
    if expected == 0:
        return None  # one category only: kappa is undefined
    return 1 - observed / expected


def _ratio(num: int, den: int) -> float | None:
    return num / den if den else None


def metrics(rows: list[dict]) -> dict:
    """rows: {"task", "source", "tests", "label", "judge"} with label and judge verdicts."""
    labels = [r["label"] for r in rows]
    judged = [r["judge"] for r in rows]
    bl = ["accept" if v == "accept" else "not" for v in labels]
    bj = ["accept" if v == "accept" else "not" for v in judged]
    not_acc = [r for r in rows if r["label"] != "accept"]
    passing_not_acc = [r for r in not_acc if r["tests"] == "fixed"]
    rejects = [r for r in rows if r["label"] == "reject"]
    accepts = [r for r in rows if r["label"] == "accept"]
    return {
        "n": len(rows),
        "exact": _ratio(sum(x == y for x, y in zip(labels, judged)), len(rows)),
        "kappa": cohen_kappa(labels, judged),
        "kappa_quadratic": cohen_kappa(labels, judged, weights="quadratic"),
        "binary_agreement": _ratio(sum(x == y for x, y in zip(bl, bj)), len(rows)),
        "binary_kappa": cohen_kappa(bl, bj, labels=("accept", "not")),
        # Of the patches a reviewer would not merge, how many did the judge flag (revise or reject)?
        "flag_recall": _ratio(sum(r["judge"] != "accept" for r in not_acc), len(not_acc)),
        # The point of a judge: patches that pass every hidden test but should not be merged.
        "passing_but_flawed": len(passing_not_acc),
        "passing_but_flawed_caught": _ratio(sum(r["judge"] != "accept" for r in passing_not_acc), len(passing_not_acc)),
        "reject_recall": _ratio(sum(r["judge"] == "reject" for r in rejects), len(rejects)),
        # Of the patches a reviewer would merge, how many did the judge also accept?
        "accept_recall": _ratio(sum(r["judge"] == "accept" for r in accepts), len(accepts)),
    }


def confusion(rows: list[dict]) -> dict:
    c = Counter((r["label"], r["judge"]) for r in rows)
    return {lab: {j: c[(lab, j)] for j in VERDICTS} for lab in VERDICTS}


def bootstrap(rows: list[dict], stat: Callable[[list[dict]], float | None], n: int = 2000,
              seed: int = 0) -> tuple[float | None, float | None]:
    """95% interval for stat(rows), resampling tasks with replacement."""
    by_task = defaultdict(list)
    for r in rows:
        by_task[r["task"]].append(r)
    tasks = sorted(by_task)
    if not tasks:
        return None, None
    rng = random.Random(seed)
    values = []
    for _ in range(n):
        sample = [r for t in rng.choices(tasks, k=len(tasks)) for r in by_task[t]]
        v = stat(sample)
        if v is not None:
            values.append(v)
    if len(values) < n // 2:
        return None, None
    values.sort()
    return values[int(0.025 * len(values))], values[min(len(values) - 1, int(0.975 * len(values)))]


def leniency(rows: list[dict]) -> float | None:
    """How much more often the judge accepts than the labels do (positive = more lenient)."""
    if not rows:
        return None
    return sum((r["judge"] == "accept") - (r["label"] == "accept") for r in rows) / len(rows)


def self_preference(rows: list[dict], own: Callable[[dict], bool]) -> float | None:
    """Difference in differences of leniency between two judges.

    Each row is one patch with its label and two verdicts: "a" from judge A and
    "b" from judge B. own(row) says whether the patch was written by judge A's
    model family. The result is how much more lenient A is than B on its own
    family's patches, minus how much more lenient A is than B on everyone
    else's. Zero means no sign of A favouring its own family; positive means A
    goes easier on its own family than B does.
    """
    mine = [r for r in rows if own(r)]
    other = [r for r in rows if not own(r)]
    if not mine or not other:
        return None

    def gap(rs):
        return (leniency([{"judge": r["a"], "label": r["label"]} for r in rs])
                - leniency([{"judge": r["b"], "label": r["label"]} for r in rs]))

    return gap(mine) - gap(other)

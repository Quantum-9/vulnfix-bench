"""Turn result rows into a comparison table (cost against pass rate)."""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path


def load_rows(paths: list[Path]) -> list[dict]:
    rows = []
    for p in paths:
        with open(p) as f:
            rows.extend(json.loads(line) for line in f if line.strip())
    return rows


def summarize(rows: list[dict]) -> list[dict]:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        groups[(r["agent"], r["model"])].append(r)
    out = []
    for (agent, model), rs in sorted(groups.items()):
        n = len(rs)
        solved = sum(r["passed"] for r in rs)
        costs = [r["cost_usd"] for r in rs if r.get("cost_usd") is not None]
        total_cost = round(sum(costs), 4) if costs else None
        out.append({
            "agent": agent,
            "model": model,
            "attempts": n,
            "fixed": solved,
            "pass_rate": round(solved / n, 3) if n else 0.0,
            "broke_functionality": sum(r["outcome"] in ("broke-functionality", "broken") for r in rs),
            "still_vulnerable": sum(r["outcome"] == "still-vulnerable" for r in rs),
            "refused": sum(r["stop"] == "refused" for r in rs),
            "mean_turns": round(sum(r["turns"] for r in rs) / n, 1) if n else 0.0,
            "output_tokens": sum(r["usage"]["output_tokens"] for r in rs),
            "total_cost_usd": total_cost,
            "cost_per_fix_usd": round(total_cost / solved, 4) if total_cost is not None and solved else None,
        })
    return out


def _fmt(v):
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.3f}".rstrip("0").rstrip(".") if v else "0"
    return str(v)


def markdown(summary: list[dict], rows: list[dict]) -> str:
    cols = ["agent", "model", "attempts", "fixed", "pass_rate", "broke_functionality",
            "still_vulnerable", "refused", "mean_turns", "total_cost_usd", "cost_per_fix_usd"]
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(_fmt(s[c]) for c in cols) + " |" for s in summary]
    tiers = sorted({r.get("difficulty", "standard") for r in rows})
    if len(tiers) > 1:
        keys0 = sorted({(r["agent"], r["model"]) for r in rows})
        lines += ["", "| difficulty | " + " | ".join(f"{a} ({m})" for a, m in keys0) + " |",
                  "|" + "---|" * (len(keys0) + 1)]
        for tier in tiers:
            cells = []
            for k in keys0:
                rs = [r for r in rows if r.get("difficulty", "standard") == tier and (r["agent"], r["model"]) == k]
                cells.append(f"{sum(r['passed'] for r in rs)}/{len(rs)}" if rs else "-")
            lines.append(f"| {tier} | " + " | ".join(cells) + " |")
    tasks = sorted({r["task"] for r in rows})
    keys = sorted({(r["agent"], r["model"]) for r in rows})
    lines += ["", "| task | " + " | ".join(f"{a} ({m})" for a, m in keys) + " |", "|" + "---|" * (len(keys) + 1)]
    for t in tasks:
        cells = []
        for k in keys:
            rs = [r for r in rows if r["task"] == t and (r["agent"], r["model"]) == k]
            cells.append(f"{sum(r['passed'] for r in rs)}/{len(rs)}" if rs else "-")
        lines.append(f"| {t} | " + " | ".join(cells) + " |")
    return "\n".join(lines)

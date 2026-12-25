"""Run the LLM judge over the labelled patch set and measure agreement with the labels.

    # grade the test split with a judge, writing one JSON line per patch
    python evals/judge/score.py run --provider github --model openai/gpt-4.1-mini --out j.jsonl

    # score one or more judgment files against the labels (no network)
    python evals/judge/score.py score evals/judge/judgments/*.jsonl

    # compare two judges for self-preference (A's family wrote the model patches)
    python evals/judge/score.py bias A.jsonl B.jsonl

`run` resumes: patches already in --out are skipped, so a run cut short by a
rate limit can be finished later with the same command.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from vulnfix_bench.agreement import VERDICTS, bootstrap, confusion, leniency, metrics, self_preference
from vulnfix_bench.judge import Judge, rule_verdict
from vulnfix_bench.tasks import load_tasks

DIR = Path(__file__).resolve().parent


def load_set(split: str) -> tuple[list[dict], dict]:
    patches = [json.loads(line) for line in (DIR / "patches.jsonl").read_text().splitlines()]
    labels = {r["id"]: r for r in map(json.loads, (DIR / "labels.jsonl").read_text().splitlines())}
    if split != "all":
        patches = [p for p in patches if p["split"] == split]
    return patches, labels


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def cmd_run(args) -> int:
    patches, _ = load_set(args.split)
    if args.limit:
        patches = patches[: args.limit]
    tasks = {t.id: t for t in load_tasks()}
    out = Path(args.out)
    done = {r["id"] for r in read_jsonl(out) if r.get("verdict")}
    judge = Judge(args.model, args.provider, args.price_in, args.price_out, args.max_cost,
                  min_interval_s=args.min_interval)
    kept = [r for r in read_jsonl(out) if r.get("verdict")]  # retry earlier failures
    out.write_text("".join(json.dumps(r) + "\n" for r in kept))
    todo = [p for p in patches if p["id"] not in done]
    print(f"{len(todo)} to judge, {len(done)} already judged", file=sys.stderr)
    errors = 0
    with out.open("a") as fh:
        for i, p in enumerate(todo, 1):
            j = judge.judge(tasks[p["task"]], p["diff"])
            row = {"id": p["id"], "judge": args.model, "provider": args.provider, **j.as_dict()}
            fh.write(json.dumps(row) + "\n")
            fh.flush()
            errors += j.verdict is None
            print(f"[{i}/{len(todo)}] {p['id']:55} {j.verdict or 'ERROR ' + j.error[:120]}", file=sys.stderr)
            if j.error == "spending cap reached":
                break
            if errors >= 5 and errors == i:
                print("stopping: the first five calls all failed", file=sys.stderr)
                break
    print(f"estimated spend ${judge.spent_usd:.4f} over {judge.calls} calls", file=sys.stderr)
    return 0


def joined(path: Path, split: str) -> tuple[str, list[dict], int]:
    patches, labels = load_set(split)
    by_id = {r["id"]: r for r in read_jsonl(path)}
    rows, missing = [], 0
    for p in patches:
        j = by_id.get(p["id"])
        if not j or not j.get("verdict"):
            missing += 1
            continue
        rows.append({"id": p["id"], "task": p["task"], "source": p["source"], "tests": p["tests"],
                     "authors": p["authors"], "label": labels[p["id"]]["verdict"], "judge": j["verdict"],
                     "rule_consistent": j["verdict"] == rule_verdict(j["root_cause"], j["completeness"], j["change"])})
    name = next(iter(by_id.values()))["judge"] if by_id else path.stem
    return name, rows, missing


def fmt(v, pct=False):
    if v is None:
        return "-"
    return f"{100 * v:.0f}%" if pct else f"{v:.2f}"


def with_ci(rows, key, pct=False):
    value = metrics(rows)[key]
    lo, hi = bootstrap(rows, lambda rs: metrics(rs)[key])
    return f"{fmt(value, pct)} ({fmt(lo, pct)} to {fmt(hi, pct)})" if lo is not None else fmt(value, pct)


def cmd_score(args) -> int:
    print(f"Split: {args.split}. 95% intervals from a bootstrap over tasks (2,000 resamples).\n")
    header = ["judge", "graded", "exact verdict", "kappa (3 verdicts)", "accept vs not: agreement",
              "flawed patches that pass every test, flagged", "rejects called reject", "good patches accepted"]
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    details = []
    for path in map(Path, args.judgments):
        name, rows, missing = joined(path, args.split)
        if not rows:
            continue
        m = metrics(rows)
        lines.append("| " + " | ".join([
            name, f"{m['n']}" + (f" ({missing} no verdict)" if missing else ""),
            with_ci(rows, "exact", True), with_ci(rows, "kappa"), with_ci(rows, "binary_agreement", True),
            f"{round(m['passing_but_flawed_caught'] * m['passing_but_flawed'])}/{m['passing_but_flawed']}"
            if m["passing_but_flawed"] else "-",
            with_ci(rows, "reject_recall", True), with_ci(rows, "accept_recall", True)]) + " |")
        cm = confusion(rows)
        details.append(f"\n**{name}**: rows are labels, columns the judge's verdict. "
                       f"Quadratic-weighted kappa {fmt(m['kappa_quadratic'])}. Verdict follows the judge's own "
                       f"scores in {sum(r['rule_consistent'] for r in rows)}/{len(rows)}.\n")
        details.append("| label \\ judge | " + " | ".join(VERDICTS) + " |\n|---|---|---|---|")
        details += [f"| {lab} ({sum(cm[lab].values())}) | " + " | ".join(str(cm[lab][j]) for j in VERDICTS) + " |"
                    for lab in VERDICTS]
        by_source = []
        for src in ("model", "reference", "crafted"):
            rs = [r for r in rows if r["source"] == src]
            if rs:
                mm = metrics(rs)
                by_source.append(f"{src} {mm['n']}: exact {fmt(mm['exact'], True)}, "
                                 f"accept-vs-not {fmt(mm['binary_agreement'], True)}")
        details.append("\nBy source: " + "; ".join(by_source) + ".")
    print("\n".join(lines + details))
    return 0


def cmd_bias(args) -> int:
    name_a, rows_a, _ = joined(Path(args.a), args.split)
    name_b, rows_b, _ = joined(Path(args.b), args.split)
    b_by_id = {r["id"]: r for r in rows_b}
    pairs = [{"id": r["id"], "task": r["task"], "label": r["label"], "source": r["source"],
              "authors": r["authors"], "a": r["judge"], "b": b_by_id[r["id"]]["judge"]}
             for r in rows_a if r["id"] in b_by_id]

    def own(r):  # the model patches come from OpenAI models
        return r["source"] == "model"

    def len_of(rs, key):
        return leniency([{"judge": r[key], "label": r["label"]} for r in rs])

    mine = [r for r in pairs if own(r)]
    other = [r for r in pairs if not own(r)]
    est = self_preference(pairs, own)
    lo, hi = bootstrap(pairs, lambda rs: self_preference(rs, own))
    print(f"Split: {args.split}, {len(pairs)} patches graded by both judges.\n")
    print("Leniency is the judge's accept rate minus the labels' accept rate on the same patches.\n")
    print(f"| patches | n | {name_a} leniency | {name_b} leniency |\n|---|---|---|---|")
    print(f"| written by OpenAI models | {len(mine)} | {fmt(len_of(mine, 'a'))} | {fmt(len_of(mine, 'b'))} |")
    print(f"| reference and crafted | {len(other)} | {fmt(len_of(other, 'a'))} | {fmt(len_of(other, 'b'))} |")
    print(f"\nSelf-preference of {name_a} relative to {name_b} (difference in differences): "
          f"{fmt(est)}" + (f", 95% interval {fmt(lo)} to {fmt(hi)}" if lo is not None else ""))
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--model", required=True)
    r.add_argument("--provider", choices=["github", "openai"], default="github")
    r.add_argument("--split", choices=["test", "dev", "all"], default="test")
    r.add_argument("--out", required=True)
    r.add_argument("--price-in", type=float)
    r.add_argument("--price-out", type=float)
    r.add_argument("--max-cost", type=float, help="stop once estimated spend reaches this (USD)")
    r.add_argument("--min-interval", type=float, default=0.0, help="seconds between calls, for rate limits")
    r.add_argument("--limit", type=int, help="judge only the first N patches")
    r.set_defaults(fn=cmd_run)
    s = sub.add_parser("score")
    s.add_argument("judgments", nargs="+")
    s.add_argument("--split", choices=["test", "dev", "all"], default="test")
    s.set_defaults(fn=cmd_score)
    b = sub.add_parser("bias")
    b.add_argument("a", help="judgments from the judge whose family wrote the model patches")
    b.add_argument("b", help="judgments from a judge of another family")
    b.add_argument("--split", choices=["test", "dev", "all"], default="test")
    b.set_defaults(fn=cmd_bias)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())

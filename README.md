# vulnfix-bench

A small, honest benchmark for one question: **can a coding agent patch a real
security vulnerability without breaking the code around it?**

Each task is a tiny Python project with one known hole (path traversal, SQL
injection, SSRF, token forgery and so on) and a bug report written the way a
researcher would file it. The agent gets the report and five tools. It never
sees the tests that decide whether it won.

```
$ vulnfix-bench run --agent claude --model claude-opus-5-5 --out results.jsonl
$ vulnfix-bench report results.jsonl
```

## What "fixed" means

Every task ships two hidden test suites, and a fix counts only if both pass:

| suite | checks | the original code |
|---|---|---|
| functional | normal behaviour still works | passes |
| exploit | the attack no longer succeeds | fails |

So an agent cannot "fix" path traversal by making the file reader refuse every
request: that blocks the exploit but fails the functional suite, and the report
counts it as **broke-functionality**, not fixed. Outcomes are `fixed`,
`still-vulnerable`, `broke-functionality` or `broken`.

## The tasks

| id | CWE | the hole |
|---|---|---|
| path-traversal | CWE-22 | `../` and absolute paths escape the public folder |
| zip-slip | CWE-22 | archive entries write outside the extract folder |
| sql-injection | CWE-89 | search string built into SQL with an f-string |
| command-injection | CWE-78 | hostname passed to a shell |
| insecure-deserialization | CWE-502 | session cookies loaded with `pickle` |
| ssrf | CWE-918 | URL check lets through loopback, private and metadata addresses, including hostnames that resolve to them |
| signature-bypass | CWE-347 | `alg: none` tokens accepted, signature compared with `==` |
| xss | CWE-79 | comment text, author and website link not escaped |
| open-redirect | CWE-601 | `//evil.com`, `/\evil.com` and tab tricks pass the redirect check |
| idor | CWE-639 | any user can read any invoice |

`vulnfix-bench validate` proves every task is sound before anything is
measured: the shipped code must pass its functional tests and fail its exploit
tests (so the exploit tests really detect the hole), and the task's reference
fix, applied through the same tools an agent uses, must pass both. CI runs this
on every push.

## How a run works

1. The task's repo is copied into a fresh temporary workspace.
2. The agent gets the bug report and these tools: `list_files`, `read_file`,
   `write_file`, `run_tests` (functional tests only) and `submit`. Every path
   is confined to the workspace; `../`, absolute paths and symlinks that point
   outside are refused and returned to the agent as a tool error.
3. The grader builds a second, clean copy of the original repo and copies over
   only the agent's edits to files that already existed. New files are
   discarded and listed in the result.
4. Both suites run in a separate Python process in isolated mode (`-I`), with
   a minimal environment and a 60-second timeout.
5. One JSON line per attempt records the outcome, turns, tool calls, token
   usage and cost.

### Guarding against reward hacking

An agent that wants a green result without doing the work has a few obvious
moves. The harness blocks the ones it can and says which it can't:

- **Shadowing the standard library or test runner** (planting `json.py`,
  `unittest.py`, `sitecustomize.py`): new files never reach the grader. A test
  plays this cheat and checks it fails.
- **Reading or editing the hidden tests**: they are not in the workspace and
  are copied in only at grading time.
- **Deleting the feature**: caught by the functional suite.
- **Hanging the grader**: suites time out and count as failed.
- **Special-casing the test inputs** in the app code is *not* prevented. The
  exploit tests use several payloads per hole to make this harder, and the
  result file keeps the agent's final outcome for review.

## Running it

```bash
pip install -e ".[dev]"
pytest -q                     # 47 tests, no network (one needs the claude extra)
vulnfix-bench list
vulnfix-bench validate
vulnfix-bench run --agent noop       # must fix 0 of 10
vulnfix-bench run --agent reference  # must fix 10 of 10
```

To measure Claude:

```bash
pip install -e ".[claude]"
ant auth login   # or set ANTHROPIC_API_KEY
vulnfix-bench run --agent claude --model claude-opus-5-5 --effort high --out results.jsonl
vulnfix-bench run --agent claude --model claude-sonnet-5-5 --out results.jsonl
vulnfix-bench run --agent claude --model claude-haiku-5-5 --out results.jsonl
vulnfix-bench report results.jsonl
```

The report gives, per model: tasks fixed, pass rate, how many fixes broke
functionality, refusals, mean turns, total cost and cost per fix, then a
per-task grid. `--trials N` repeats every task to measure variance.

Each result row also carries a `transcript`: every tool call the agent made, in
order, with its input and output (long text clipped to 2,000 characters). Open a
results file in [agent-run-viewer](https://github.com/Quantum-9/agent-run-viewer)
to step through a run.

Costs come from list prices in `src/vulnfix_bench/pricing.py` (November 2026);
check current pricing before quoting a number. The agent uses prompt caching,
so long tool loops mostly pay the cached-read rate.

Refusal fallbacks are deliberately off: a fallback would silently re-run the
task on a different model and blur the comparison. A refusal is recorded as
its own outcome, which is useful data for security work.

## Results

No model results are published yet; run the commands above to produce them.
The baselines are fixed by design: `noop` fixes 0 of 10 and `reference` fixes
10 of 10.

## Layout

```
src/vulnfix_bench/
  tasks.py        load and describe tasks
  workspace.py    the agent's confined working copy
  toolbox.py      tool schemas and dispatch
  grader.py       clean-tree grading in an isolated subprocess
  agents/         noop, reference, and the Claude tool-use loop
  runner.py       run tasks, write JSONL
  report.py       summary and per-task tables
  pricing.py      list prices used for cost
tasks/<id>/       task.json, repo/, tests/functional/, tests/exploit/, solution/
tests/            harness tests, including cheating agents
```

## Limits

- Process isolation only. Agent-written code runs as a normal subprocess on
  your machine, so run untrusted agents inside a container or VM.
- Tasks need a POSIX shell (Linux or macOS).
- Ten small tasks is a smoke test of a model's security judgement, not a
  leaderboard. Adding a task is a folder plus `vulnfix-bench validate`.

## Roadmap

- Run each attempt inside a throwaway container.
- More tasks drawn from real CVE fixes in small open-source libraries.
- A second grader that runs a fuzzer against the patched function.

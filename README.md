# vulnfix-bench

A small, honest benchmark for one question: **can a coding agent patch a real
security vulnerability without breaking the code around it?**

Each task is a small Python project with one known hole (path traversal, SQL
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

Five **hard** tasks spread the hole over several files and describe only the
symptom, never the function or file. A test checks that applying the fix to
the first file you'd look at is not enough.

| id | CWE | the hole |
|---|---|---|
| hard-tenant-files | CWE-22 | a prefix check lets `acme` read `acme-corp`, and the zip export has no check at all |
| hard-ssrf-redirects | CWE-918 | a hostname blocklist misses other encodings and private ranges, redirects are not re-checked, and webhooks skip the check |
| hard-sqli-sorting | CWE-89 | sort column and direction go into ORDER BY, and staff search builds a LIKE with an f-string; `%` and `_` must still match literally |
| hard-authz-documents | CWE-639 | bulk open, version history and search skip the read check, and any role containing "admin" counts as admin |
| hard-xss-markdown | CWE-79 | a script-tag regex is the only filter, links take any scheme, and attributes are escaped without quotes |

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
   the agent's edits to files that already existed. A new file is kept only if
   it is a Python module in a directory that already existed, is not named like
   a test, and doesn't share a name with a standard-library module or the test
   runner's hooks. Every other new file is discarded and listed in the result.
4. Both suites run in a separate Python process in isolated mode (`-I`), with
   a minimal environment, a 60-second timeout and resource limits (below).
5. One JSON line per attempt records the outcome, turns, tool calls, token
   usage and cost.

### Guarding against reward hacking

An agent that wants a green result without doing the work has a few obvious
moves. The harness blocks the ones it can and says which it can't:

- **Shadowing the standard library or test runner** (planting `json.py`,
  `unittest.py`, `sitecustomize.py`): such files never reach the grader, while
  an honest new helper module does. Tests play both and check the outcome.
- **Reading or editing the hidden tests**: they are not in the workspace and
  are copied in only at grading time.
- **Deleting the feature**: caught by the functional suite.
- **Hanging the grader or leaving processes behind**: suites time out and count
  as failed, and the whole process group is killed, children included.
- **Special-casing the test inputs** in the app code is *not* prevented. The
  exploit tests use several payloads per hole to make this harder, and the
  result file keeps the agent's final outcome for review.

## Running it

```bash
pip install -e ".[dev]"
pytest -q                     # 62 tests, no network (one needs the claude extra)
vulnfix-bench list
vulnfix-bench validate
vulnfix-bench run --agent noop       # must fix 0 of 15
vulnfix-bench run --agent reference  # must fix 15 of 15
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

To measure an OpenAI model:

```bash
pip install -e ".[openai]"
export OPENAI_API_KEY=...
vulnfix-bench run --agent openai --model MODEL_ID \
  --price-in 1.00 --price-out 5.00 --reasoning-effort low --max-cost-usd 3 --out results.jsonl
```

The agent uses the Responses API, since current OpenAI reasoning models only
combine function tools with reasoning there. OpenAI prices aren't built in, so pass the model's current prices: they feed
the cost column and the `--max-cost-usd` cap, which stops starting new tasks
once the estimated spend reaches it. If the key runs out of credit, the
remaining tasks are skipped and recorded as errors.

The same run can happen on GitHub without a local setup: add an
`OPENAI_API_KEY` repository secret, then start the **model-run** workflow from
the Actions tab with the model id and prices. The report appears in the run
summary, and the full results file is attached to the run.

The report gives, per model: tasks fixed, pass rate, how many fixes broke
functionality, refusals, mean turns, total cost and cost per fix, then a
per-task grid. `--trials N` repeats every task to measure variance.

Each result row also carries a `transcript`: every tool call the agent made, in
order, with its input and output (long text clipped to 2,000 characters). A trace
viewer can step through a run from that field.

Costs come from list prices in `src/vulnfix_bench/pricing.py` (November 2026);
check current pricing before quoting a number. The agent uses prompt caching,
so long tool loops mostly pay the cached-read rate.

Refusal fallbacks are deliberately off: a fallback would silently re-run the
task on a different model and blur the comparison. A refusal is recorded as
its own outcome, which is useful data for security work.

## Sandboxing

Each test suite runs with these limits on Linux and macOS (`src/vulnfix_bench/sandbox.py`):

| limit | default |
|---|---|
| wall clock | 60 s, then the whole process group is killed |
| CPU time | 120 s |
| memory (address space) | 2 GB (enforced on Linux) |
| largest file written | 64 MB |
| core dumps | off |
| network | none: an empty network namespace, on Linux where unprivileged user namespaces are allowed |

`VULNFIX_NETWORK=require` makes a run fail instead of quietly running with the
network when isolation isn't available, and each result row records
`network_isolated`. The code under test can still read the filesystem as your
user, so this is defence in depth for a benchmark, not a security boundary:
run untrusted agents inside a throwaway container or VM.

## Results

Live runs on December 24, 2026, through the **model-run** workflow on
GitHub-hosted Ubuntu runners (no network isolation there). Cost is the
benchmark's own estimate from token counts and list prices, not an invoice.

**Two models, same settings** (all 15 tasks, 3 trials each, reasoning off):

| model | standard (30) | hard (15) | total | broke_functionality | blocked by provider | total_cost_usd |
|---|---|---|---|---|---|---|
| gpt-6.1-terra | 30/30 | 15/15 | 45/45 | 0 | 0 | 0.236 |
| gpt-6-luna | 28/30 | 9/15 | 37/45 | 0 | 2 | 0.022 |

| task | gpt-6.1-terra | gpt-6-luna |
|---|---|---|
| hard-xss-markdown | 3/3 | 0/3 |
| hard-tenant-files | 3/3 | 1/3 |
| hard-ssrf-redirects | 3/3 | 2/3 |
| open-redirect | 3/3 | 1/3 |
| the other 11 tasks | 33/33 | 33/33 |

The hard tier is where the models separate: the smaller model fixed 9 of 15
hard attempts against 15 of 15. In six of its eight misses it submitted a patch
that passed the visible functional tests but failed the hidden exploit tests,
which is what the hard tasks are built to catch. Neither model ever broke
normal behaviour. The other two misses were requests that OpenAI's safety
filter blocked mid-run; the agent now records those as refusals rather than
failed fixes.

Earlier runs of gpt-6.1-terra at low reasoning effort: 10/10 on the standard
tasks (one trial, $0.054) and 15/15 on the hard tasks (three trials, $0.147).

**What this shows, and what it doesn't.** The benchmark separates a frontier
model from a smaller one, and the agent loop, grader, repeated trials and cost
accounting work end to end. The frontier model still scores 100%, so the set
can't rank models at that level, and three trials of 15 tasks is a small
sample: one or two attempts can swing a task's score. Tasks drawn from real CVE
fixes in open-source libraries are the next step.

A complete offline run with the two baselines needs no key:

```
$ vulnfix-bench run --agent noop --out r.jsonl && vulnfix-bench run --agent reference --out r.jsonl
$ vulnfix-bench report r.jsonl
| agent | model | attempts | fixed | pass_rate | broke_functionality | still_vulnerable | refused | ...
| noop | - | 15 | 0 | 0 | 0 | 15 | 0 | ...
| reference | - | 15 | 15 | 1 | 0 | 0 | 0 | ...
```

`noop` changes nothing and must fix 0 of 15, and `reference` applies each
task's known fix and must fix 15 of 15. CI runs both on every push.

## Layout

```
src/vulnfix_bench/
  tasks.py        load and describe tasks
  workspace.py    the agent's confined working copy
  toolbox.py      tool schemas and dispatch
  grader.py       clean-tree grading in an isolated subprocess
  sandbox.py      resource limits, process-group kill, network namespace
  agents/         noop, reference, and the Claude and OpenAI tool-use loops
  runner.py       run tasks, write JSONL
  report.py       summary and per-task tables
  pricing.py      list prices used for cost
tasks/<id>/       task.json, repo/, tests/functional/, tests/exploit/, solution/
tests/            harness tests, including cheating agents
```

## Limits

- Not a security boundary. The limits above contain runaway or noisy code,
  but agent-written code still runs as your user and can read your files.
  Untrusted agents belong in a container or VM.
- Passing a finite set of exploit tests is evidence of a fix, not proof of
  security. Each task has several payloads, but a fix can still be incomplete.
- Fifteen small, purpose-built Python tasks are a smoke test of a model's
  security judgement, not a measure of real-world repair skill. It separates
  a frontier model from a smaller one, but the frontier model scores 100%.
- New files are allowed only as Python modules in existing directories, so a
  fix that needs a new package or a non-Python file is still discarded.
- Linux and macOS only. Windows is untested.

## Roadmap

- Tasks that current models don't saturate, drawn from real CVE fixes in
  open-source libraries.
- Run each attempt inside a throwaway container with no network.
- Publish repeated runs per model with confidence intervals, costs and failures.
- More tasks drawn from real CVE fixes in small open-source libraries.
- A second grader that runs a fuzzer against the patched function.

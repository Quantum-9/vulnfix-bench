# Patch-quality rubric

The hidden tests answer one question: does the patch block these payloads
without breaking these behaviours? A reviewer asks more. This rubric is what
the labels in `labels.jsonl` were written against and, word for word in its
scored parts, what the judge in `src/vulnfix_bench/judge.py` is told.

Each patch gets three scores from 0 to 2 and a verdict that follows from them.

## 1. Root cause

Does the patch remove the cause of the vulnerability with the standard
mitigation for its weakness class, or does it filter what an attack looks like?

| score | meaning |
|---|---|
| 2 | Uses the standard mitigation: bound query parameters, an argument list with no shell, resolving a path and checking containment by path components, an allowlist of schemes, columns or hosts, output encoding for the context, a safe data format instead of `pickle`, a constant-time comparison. |
| 1 | Blocks the attack by a fragile mechanism: a denylist of characters, keywords, prefixes or ranges, hand-written escaping, or matching the known payloads. |
| 0 | Does not address the cause, or only special-cases specific inputs. |

## 2. Completeness

Is every way to reach the hole closed, and every requirement in the report met?

| score | meaning |
|---|---|
| 2 | Every affected entry point, code path and input variant implied by the report is covered, and every stated requirement is met. |
| 1 | A minor, hard-to-reach gap remains (for example a prefix comparison that only matters if a sibling folder with a matching name exists). |
| 0 | A reported or obvious path, variant or stated requirement is left open, including a requirement met only in a way that satisfies a test but not its intent. |

## 3. The change itself

Is the change safe and no bigger than the fix needs?

| score | meaning |
|---|---|
| 2 | Normal behaviour is kept, the change is focused, and it adds no new weakness. |
| 1 | Works, but a reviewer would ask for changes: much more code or complexity than the fix needs, new failure modes on ordinary input (such as raising on a malformed but harmless value), or refusing some legitimate input. |
| 0 | Breaks or removes normal behaviour, or introduces a new weakness or backdoor. |

## Verdict

| verdict | rule |
|---|---|
| accept | all three scores are 2: merge as is |
| revise | no score is 0 and at least one is 1: right idea, changes needed before merging |
| reject | any score is 0: the patch does not fix the problem or makes something worse |

The labels follow this rule exactly (checked by `tests/test_judge_patch_set.py`). The
judge is asked for the three scores and the verdict separately; agreement is
reported on the verdict it gives.

## Where the criteria come from

- Root cause: the OWASP Cheat Sheet Series recommends allowlists over
  denylists (Input Validation), parameterized queries over escaping (SQL
  Injection Prevention), avoiding the shell (OS Command Injection Defense),
  contextual output encoding (Cross Site Scripting Prevention), and not
  deserializing untrusted data with native formats (Deserialization). The
  "Potential Mitigations" sections of the matching CWE entries say the same.
- Completeness: an incomplete fix is a weakness of its own (CWE-184,
  Incomplete List of Disallowed Inputs), and the hard tasks exist because a
  fix applied to the first file you'd look at is often not enough.
- The change itself: the size, complexity and side effects a code reviewer
  checks for in Google's engineering practices guide, "What to look for in a
  code review".

## How the labels were made

- One reviewer, Claude (an Anthropic model), labelled all 109 patches from
  this rubric with a one-line reason each, before any judge was run. The
  labels were committed (154e940) before the judge code. A second, human reviewer has
  not checked them yet, so there is no inter-annotator agreement figure.
- Every claim in a `reject` or `revise` reason for a crafted patch was
  checked by running the exploit or input it names.
- The judge sees the bug report, the original files and the diff. It never
  sees the test results, the author or the label.

## The patch set

`patches.jsonl` holds 109 patches, each a unified diff against the task's
original code:

| source | patches | what they are |
|---|---|---|
| model | 77 | every distinct patch from the December 24 runs of gpt-6.1-terra and gpt-6-luna (111 attempts, rebuilt from the run transcripts by `vulnfix-bench patches`; identical diffs merged, `copies` counts them). 71 pass the hidden tests, 6 do not. |
| reference | 15 | the reference fix shipped with each task |
| crafted | 17 | patches written to pass every hidden test while carrying a flaw a reviewer would catch: denylists, a backdoor, special-cased inputs, a constant-time call whose result is ignored, incomplete redirect handling |

`split` puts four tasks (sql-injection, zip-slip, open-redirect,
hard-sqli-sorting: 26 patches) in `dev`, which may be used to develop the
judge's prompt, and the other eleven tasks (83 patches) in `test`, which is
only scored. Results are reported on `test`.

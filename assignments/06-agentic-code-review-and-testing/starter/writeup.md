# Week 6 writeup: guardrails, two PRs, human vs. AI review

**Implementing agent:** Claude Code CLI (Sonnet 5.5), one-shot prompt per task.
**AI reviewer:** Claude Code (Sonnet 5.5), run as a separate read-only session per PR. It saw
the PR description and diff and could read the code and run small probes, but it did not see
my review notes. Its findings were posted as inline PR review comments. *Not* CodeRabbit,
Graphite or Copilot: none of them was set up on my account, so I used this instead.

| PR | Task | Result |
|---|---|---|
| [#1](https://github.com/abdokzkz25-ui/AI-Augmented-Software-Engineering/pull/1) | Streak, `GET /habits/{id}/streak` | merged, 14 tests on its branch |
| [#2](https://github.com/abdokzkz25-ui/AI-Augmented-Software-Engineering/pull/2) | Validation of names and days | merged, 23 tests on its branch |

After both merges, `make check` passes with **34 tests**.

## Part I: guardrails

Files: `pyproject.toml` (black and ruff, 100 columns, Python 3.10 target),
`requirements-dev.txt`, and a `Makefile`.

```bash
pip install -r requirements.txt -r requirements-dev.txt
make check     # ruff check . && black --check . && pytest   (stops at the first failure)
make format    # ruff check --fix . && black .
```

| Tool | Catches | Proof |
|---|---|---|
| `ruff` (E, W, F, I, B, UP, SIM) | unused imports, `== None`, import order, bugbear patterns, outdated syntax | `import os` and `x==None` in a scratch file: `F401`, `E711`, exit **2** |
| `black --check` | formatting drift | the **untouched starter** failed: `would reformat main.py` |
| `pytest` | behavior | a temporary `assert 1 + 1 == 3`: `1 failed, 3 passed`, `make: *** [test] Error 1`, exit **2** |

The starter failing `black` out of the box is why
[`892777d`](https://github.com/abdokzkz25-ui/AI-Augmented-Software-Engineering/commit/892777d)
is a formatting-only commit before any feature work. Otherwise both feature diffs would have
been full of reformatting noise.

The guardrails also caught one of my own mistakes. I wrote a test using `%` formatting, and
`ruff` (`UP031`) failed the build before I could push it.

## Part II: per-PR process

Each task got its own branch and its own `claude -p` session with a one-sentence prompt,
both running at the same time. I committed the agent's output untouched, then reviewed it.
That way the PR history shows three stages: **agent → my review fixes → AI-review fixes**.

## Comparison: my review vs. the AI's

### PR #1, streak

| Finding | Me | AI |
|---|---|---|
| Streak shows **0 every morning** until today's check-in: a 10-day run reads 0 at 8 am | ✅ fixed | ➖ noticed it, but only asked us to "confirm it is what's wanted", after the fix was in |
| Test replaced the whole `datetime.date` class in `main`; brittle, and it would clash with PR #2's use of `date` | ✅ replaced with a `today()` seam | ❌ |
| Timezone: "today" is the server's date | ✅ noted as a tradeoff | ❌ |
| Unvalidated `day` strings like `2026-1-2` are silently skipped | ➖ left to PR #2 | ✅ |
| README not updated | ❌ | ✅ |
| Setup check-ins not asserted, so a failed POST could pass as streak 0 | ❌ | ✅ |
| Missing boundaries: only a future day, gap at yesterday | ❌ | ✅ |
| Tests write to the real `habits.db` | ❌ | ✅ (declined: predates both PRs) |

### PR #2, validation

| Finding | Me | AI |
|---|---|---|
| Name checked after `strip()` but stored untrimmed (`"  Read  "`) | ✅ fixed | ❌ (it was already fixed when the AI looked) |
| **Lone surrogate `"\ud800"` returns 500** (name or day): the default 422 body echoes the input, which can't be encoded | ❌ | ✅ **real bug**, proven with a probe |
| Name of only invisible characters (`\u200b`) passes as non-empty | ❌ | ✅ |
| Leap-day test doesn't check the stored value | ❌ | ✅ |
| Future dates and duplicate check-ins still allowed | ✅ noted as out of scope | ❌ |
| Tests write to the real `habits.db` | ❌ | ✅ (declined) |

**Where the AI was better:** adversarial input and test hygiene. It ran a probe and found a 500
I would not have thought to try, and it noticed every place a test could pass for the wrong
reason. **Where it was worse:** product meaning and design. It missed that a streak dropping to 0
overnight is a user-facing bug. It didn't flag that patching a stdlib class in tests is fragile.
It treated the task wording as the spec instead of asking what a user would expect. It also
said *"I did not run `make check`, so the PR's '19 passed' is unverified"*. That was honest,
but it means its approval was not backed by the build. The guardrails had to do that.

## What I learned

Guardrails and LLM review catch different things, so I want both. `make check` is
cheap, never misses what it covers, and it caught me as well as the agent. The AI reviewer was
best at edge cases and missing tests, and worst at intent: what the feature should mean for
the person using it. That part stayed my job. I'm comfortable treating AI review comments as a
fast, wide second pass whose findings must each be reproduced before acting. The surrogate bug
was real. I declined or deferred 4 of its 10 findings: the test database (twice), the
yesterday rule, and the day format, which PR #2 covers. I'm not comfortable letting it be the only
reviewer, or letting its "approve" stand in for a green build.

## Follow-up not done

Point the tests at a temporary database (monkeypatch `main.DB_PATH` to `tmp_path`). Both
AI reviews raised it. It predates these PRs, so it should be its own change.

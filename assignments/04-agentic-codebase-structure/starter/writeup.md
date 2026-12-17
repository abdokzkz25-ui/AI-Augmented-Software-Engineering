# Week 4 writeup: an agent-ready link shortener

**Agent:** Claude Code (CLI, Sonnet 5.5) · **Task:** 1, custom alias · **Result:** `pytest`,
19 passed (3 original + 16 new), run twice.
The three agent sessions are in [`docs/agent-sessions.md`](docs/agent-sessions.md).

| Artifact | File | Claude Code mechanism |
|---|---|---|
| Repository guidance | `AGENTS.md` | `CLAUDE.md` contains `@AGENTS.md`, which imports it at session start |
| Scoped instruction | `.claude/rules/tests.md` | rule with `paths:` frontmatter, loaded when a matching file is read |
| Reusable workflow | `.claude/skills/implement-task/SKILL.md` | Agent Skills standard; run as `/implement-task <task>` |

**1. What is in `AGENTS.md`, and why load it everywhere?**
It covers what the service does, where each file is, the three commands, product boundaries,
the four-step change workflow, and four traps that are hard to see from one file:
the `/{code}` catch-all route, `CREATE TABLE IF NOT EXISTS` not changing an existing
database, generated codes depending on row ids, and `links.db` surviving between runs. Any
task can hit those, so they belong in the context every session starts with. It is
44 lines. Anything narrower went elsewhere.

**2. What did I scope, and when does it load?**
The testing rules: test through `TestClient` only, cover success and failure, keep tests
independent, assert on what a caller sees, and use unique values because the database
persists. The `paths:` pattern (`test_*.py`, `tests/**/*.py`) means Claude Code adds the rule
only after it reads a matching file.
It worked. The implementing agent's first attempt was a scripted edit that imported `encode`
and `get_db` into the test file, and the permissions blocked it. Once it read `test_main.py`,
the rule loaded, and it said *"A rule for this repo's tests says to
use only the HTTP API, with no `encode`, `get_db` or SQL"*, and rewrote the collision test
to work out upcoming codes from a code the API had just returned.

**3. What does the workflow encode?**
The seven required steps, plus two checks: the new test has to fail because the feature is
missing, not because of a typo, and the suite runs twice because the database persists.

**4. How does Claude Code find each artifact?**
`CLAUDE.md` loads at session start, and its import brings in `AGENTS.md`. Path rules wait
for a matching file. The skill's name and description load up front (the session's init
event listed `implement-task`). The body loads on `/implement-task 1`, or when the model
matches a task to the description.

**5. What did planning and review add?**
Planning found the most important bug before any code existed. An alias can claim a code
that a future row id will generate. The starter's `UPDATE` would then fail, and because the
rollback restores the id counter, every later request without an alias would fail the
same way. It also noticed that `/docs` and `/redoc` match before `/{code}`. Both became
requirements in the implementation prompt, with a test for each. The review tried
`shorten`, `openapi`, `Docs`, `-`, `_` and `static` as aliases, and they all redirected.
It returned **ACCEPT**, with two non-blocking notes: the reserved list is kept by hand, and the
collision test assumes nothing else writes to the database during the run.

**6. What did I learn?**
Writing guidance is mostly deciding *when* each piece should load. The traps list paid off
most: the planner's findings match three of the four traps. The scoped rule changed the
agent's course mid-task with nobody stepping in. Separate sessions with separate
permissions also helped: the reviewer hadn't written the code, so it tried to break it.

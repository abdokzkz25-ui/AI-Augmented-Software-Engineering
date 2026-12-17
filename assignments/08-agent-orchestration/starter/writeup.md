# Week 8 writeup: the Recipe Box sprint

**Agents:** Claude Code CLI (`claude -p`, Sonnet 5.5) for every agent, each a separate
session. **Result:** tasks 1, 2 and 3 merged into `week8-abdokzkz25-ui`; `pytest` passes
25 tests.
Evidence: [`docs/parallel-agents.md`](docs/parallel-agents.md),
[`docs/generator-critic-transcript.md`](docs/generator-critic-transcript.md),
[`orchestration/`](orchestration/).

## Part I — two concurrent agents

| | Agent A | Agent B |
|---|---|---|
| Task | 1, `GET /shopping-list?ids=` | 2, `GET /recipes?tag=` |
| Worktree / branch | `../week8-task-a` / `week8-task-a` | `../week8-task-b` / `week8-task-b` |
| Started | 01:54:09.270 | 01:54:09.270 |
| Finished | 01:54:45 (36 s) | 01:54:28 (19 s) |
| Tests after | 9 | 5 |

Both ran at the same time: 36 s of wall-clock time for 55 s of agent work. Each worktree is
a full checkout with its own `recipes.db` next to its own `main.py`, so the two test suites
never shared a database. Each agent's prompt said to work only inside its directory and not
to commit. I reviewed each diff, committed it on its branch, and merged both with `--no-ff`.

**Collisions and risks.**
- **Textual:** none happened. Agent A appended its code and tests at the end of the files.
  Agent B changed `list_recipes` in the middle and put its tests before the last existing
  test, so git merged without a conflict. That was luck, not design. Agent A even warned
  that parallel tasks would "probably add code to the same places".
- **Semantic:** the real risk is two changes that merge cleanly but break together. I ran
  the combined suite after the merge (11 passed) rather than trusting the clean merge.
- **Shared state:** two dev servers on one port, or one shared database file, would have
  collided. Separate worktrees avoided the database problem, and the agents weren't allowed
  to start servers.
- **Decisions made in parallel:** each agent chose its own API conventions. A returns 422
  for malformed `ids` and 404 naming *all* unknown ids. B treats `tag` as exact and
  case-sensitive. Neither knew about the other's choices; a human has to reconcile them.

## Part II — generator–critic loop (task 3, scaling)

`orchestration/generator_critic.py` runs the loop.
- The **generator** keeps one session across rounds and may edit files.
- The **critic** is a fresh, read-only session each round. It scores the diff against
  `orchestration/rubric.md` (correctness, tests, clarity, 1–5 each) and must show how to
  reproduce any blocker or major issue.
- The script commits the code after every generator turn.

| Round | Verdict | Corr. / Tests / Clarity | What the critic found |
|---|---|---|---|
| 1 | REVISE | 2 / 3 / 4 | `1½ cups` × 2 gave `2½` (half-scaled); `1 and 1/2 cups` half-scaled; an oversized id gave **500** |
| 2 | APPROVE | 4 / 4 / 4 | 3 minor issues: `1 cup, plus 2 tbsp`, `.5 cup`, test gaps |
| 3 | APPROVE | 4 / 4 / 4 | 1 minor issue: `1 large egg plus 1 yolk` half-scaled |
| 4 | REVISE | **2** / 4 / 4 | **the round-3 fix added catastrophic regex backtracking**: `'1 ' + 'a'*400` ran for over 120 s, and a 20,000-space run took 21 s per request |
| 5 | REVISE | 3 / 4 / 4 | numbers that are part of a name were scaled: `2% milk` → `4% milk` |
| 6 | **APPROVE** | 4 / **5** / 4 | none |

**Five revision rounds.** Commits `45f6041` → `d0a2cd2` → `2ed6aba` → `70c326a` →
`f8188c7` → `9752a19`; the full transcript is in `docs/`.

Two changes to the loop, both visible in the git history:
1. **The stop rule.** The first run stopped on any APPROVE and ended after round 2 with three
   minor issues still listed. I changed the rule to *APPROVE with no open issues* (`316c848`)
   and resumed the same generator session. Rounds 4 and 5 found a performance bug and a data
   bug, both worse than anything left open in round 2, so the stricter rule paid for itself.
2. **An orchestrator bug.** After round 5's REVISE, my loop still asked the generator for a
   revision that no critic would review. That was an off-by-one at the round cap. I fixed it
   (`3bd3ae9`), raised the cap from 5 to 7, and had the pending change reviewed as round 6
   instead of trusting it.

Known limit, stated by the generator and accepted: a size without a hyphen is still scaled
(`9 inch pie crust` × 2 → `18 inch`). Parsing free-text ingredients will always have such a
tail.

## Autonomy and supervision

| Agent | Could | Could not | How I supervised |
|---|---|---|---|
| Part I agents A and B | edit in its own worktree, run `pytest`, `git diff/status` | commit, start servers, reach the network, other shell commands | read each diff, committed and merged myself, ran the combined suite |
| Generator | edit files, run `pytest` | commit, other shell commands | the critic each round, plus the orchestrator's per-round commits |
| Critic | read, `git diff/log`, `pytest`, `python -c` probes | `Edit`/`Write` (disallowed outright) | read every verdict; checked that its reproductions were real |

Every agent ran in `acceptEdits` or `default` permission mode with an explicit tool allowlist.
No agent ran with permissions bypassed. Commits were never delegated: each one is either mine
or the orchestrator's, so `git log` always shows who changed what.

## What I learned

Parallel agents are cheap speed as long as their work can't touch, and worktrees make that
true for files and databases but not for decisions. A clean merge only proves the lines
didn't overlap, so the combined test run and a human read of both APIs are the real
integration step. The generator–critic loop was most valuable *after* the first approval.
Each fix created a new problem: the regex fix for compound quantities introduced a
denial-of-service bug that only an adversarial reviewer with a probe would find. The stop
rule matters as much as the rubric. "Approve" with known issues listed is not done, and an
orchestrator needs the same care as the code it runs: mine had an off-by-one that left an
unreviewed change behind.

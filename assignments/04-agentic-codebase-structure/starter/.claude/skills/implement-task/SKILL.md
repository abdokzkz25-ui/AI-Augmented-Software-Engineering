---
name: implement-task
description: Implement one feature from docs/TASKS.md test-first, with the smallest change that satisfies it. Use when asked to build, complete or pick up a task from the backlog.
argument-hint: <task number or name>
---

# Implement a task

Task to implement: $ARGUMENTS

Work through the steps in order. Do not start step 4 before step 3 is written out.

1. **Read the task.** Open `docs/TASKS.md` and find the task. Read `AGENTS.md` for the
   commands, boundaries and known traps. If no task matches, stop and ask.
2. **Inspect the code.** Read the routes, models and schema the task touches in `main.py`,
   and the tests that cover them now.
3. **State the plan.** Write down the expected behavior for each accepted and rejected
   input with its status code, the files you will change, and which existing behavior must
   stay the same.
4. **Write a failing test.** Add behavioral tests for success and for at least one failure
   or edge case. Run `pytest` and confirm the new tests fail because the feature is
   missing, not because of a typo or import error.
5. **Implement.** Make the smallest change that satisfies the task. No unrelated cleanup.
6. **Verify.** Run the full `pytest` suite twice, because `links.db` is kept between runs.
   If a test fails, fix the code. Change a test only if it contradicts the task.
7. **Summarize.** Report what changed in each file, the actual `pytest` result, and any
   remaining risk or case you chose not to handle.

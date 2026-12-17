# Part I: two agents in parallel worktrees

Two `claude -p` sessions (Sonnet 5.5) were started in the same second, each in its own git
worktree and on its own branch. Permissions: edit files, run `pytest`, `git diff` and
`git status`; no commits, no network, no other shell commands.

```bash
git worktree add ../week8-task-a -b week8-task-a week8-abdokzkz25-ui
git worktree add ../week8-task-b -b week8-task-b week8-abdokzkz25-ui
```

## Agent A: task 1, shopping list

Started 01:54:09.270, finished 01:54:45.374 (33 s, 11 turns).

**Prompt:**

```text
Implement task 1 (Shopping list) from docs/TASKS.md in this worktree: `GET /shopping-list?ids=1,2,3` merges the ingredients of the given recipes into a de-duplicated list. Decide and test what happens with an unknown id, a malformed ids value and an empty one. Add tests to test_main.py and run pytest. Work only inside this directory. Do not commit.
```

**Final answer:**

> I added `GET /shopping-list` to `main.py` and six tests to `test_main.py`. `pytest -q` passes all 9 tests (3 existing, 6 new). Nothing is committed.
>
> The response looks like `{"ingredients": ["Flour", "milk", "2 eggs"]}`.
>
> **The three cases you asked me to decide:**
>
> | Input | Result | Why |
> |---|---|---|
> | Unknown id (`1,99999`) | 404, naming every unknown id | A partial list could look complete, and you'd miss ingredients when shopping. |
> | Malformed (`abc`, `1.5`, `-1`, `1,,2`, `1,`, more than 18 digits) | 422 | Bad input is rejected rather than guessed at. The length limit stops huge numbers from crashing the database query. |
> | Empty (`ids=` or only spaces) | 200 with `{"ingredients": []}` | Selecting no recipes gives an empty list. |
>
> Leaving out `ids` altogether also returns 422.
>
> **How merging works:**
> - Ingredients that differ only in capitals or extra spaces count as one, and the first spelling seen is kept.
> - The list follows the order of the ids you pass, and blank ingredients are dropped.
> - Quantities aren't added up, so `100 g flour` and `200 g flour` stay as two lines. Repeating an id has no effect.
>
> I didn't add the endpoint to `README.md`. If you're running the other tasks in parallel worktrees, expect merge conflicts in `main.py` and `test_main.py`, since they will probably add code to the same places.

## Agent B: task 2, tag filter

Started 01:54:09.270, finished 01:54:28.626 (16 s, 9 turns).

**Prompt:**

```text
Implement task 2 (Tag filter) from docs/TASKS.md in this worktree: `GET /recipes?tag=breakfast` returns only recipes with that tag; without `tag` the endpoint behaves as now. Add tests to test_main.py and run pytest. Work only inside this directory. Do not commit.
```

**Final answer:**

> `GET /recipes?tag=breakfast` now returns only the recipes with that tag, and `GET /recipes` without `tag` behaves as before. pytest reports 5 passed: the 3 existing tests and 2 new ones. Nothing is committed.
>
> - **Change:** in `main.py`, `list_recipes` takes an optional `tag` and filters on it. In `test_main.py`, the new tests cover filtering, the unfiltered list and an unknown tag.
> - **Matching:** it's exact and case-sensitive, so `tag=break` or `tag=Breakfast` won't match `breakfast`. An empty `?tag=` only matches recipes that have an empty-string tag.
> - **Filtering in Python:** tags are stored as JSON text, so all rows are loaded and then filtered. That's fine at this app's size.
> - **Test data:** the tests write to the real `recipes.db`, as the existing ones do, so the new tests use random tags to stay repeatable.

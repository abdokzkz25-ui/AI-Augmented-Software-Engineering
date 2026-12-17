# Critic rubric

Score each criterion from 1 to 5.

| Criterion | 5 means |
|---|---|
| **Correctness** | Every input the task implies gives a sensible result: plain numbers, decimals, fractions and mixed numbers, ingredients with no quantity, a bad or missing `factor`, an unknown recipe. Nothing that a user can send causes a 500. The stored recipe is never changed. |
| **Tests** | Each behavior above has a test through the HTTP API, including failure cases. Tests pass when run alone or in any order, and on a database that already has rows. |
| **Clarity** | Parsing and formatting are small named functions, the rules are visible in the code, the response shape matches `GET /recipes/{id}`, and nothing unrelated changed. |

**APPROVE** only when no issue of severity `blocker` or `major` remains and every score is
4 or higher. Otherwise **REVISE**. The loop stops only on an APPROVE with an empty issue list,
so list a `minor` issue only if you would really want it fixed. Report only issues you can point to in the code, and show
how to reproduce each `blocker` or `major` one.

# Generator–critic transcript: task 3, ingredient scaling

Produced by `orchestration/generator_critic.py`. Both agents are Claude Code (`claude -p`,
Sonnet 5.5). The **generator** kept one session for all rounds, with edit permission but no
commits. The **critic** was a new read-only session each round, with Edit and Write
disallowed. It saw the diff, the rubric (`orchestration/rubric.md`) and its own previous
verdict, never the generator's reasoning. The orchestrator committed the code after every
generator turn; the commit is given for each round.

| Round | Commit | Verdict | Correctness | Tests | Clarity | Open issues |
|---|---|---|---|---|---|---|
| 1 | `45f6041` | **REVISE** | 2 | 3 | 4 | 4 |
| 2 | `d0a2cd2` | **APPROVE** | 4 | 4 | 4 | 3 |
| 3 | `2ed6aba` | **APPROVE** | 4 | 4 | 4 | 1 |
| 4 | `70c326a` | **REVISE** | 2 | 4 | 4 | 2 |
| 5 | `f8188c7` | **REVISE** | 3 | 4 | 4 | 1 |
| 6 | `9752a19` | **APPROVE** | 4 | 5 | 4 | 0 |

Rounds 1–2 ran with the first stop rule (stop on any APPROVE), and round 2 was approved
with three minor issues open. The stop rule then changed to *APPROVE with no open issues*
(commit `316c848`), and the same generator session was resumed. After round 5 an off-by-one
in the orchestrator asked for a revision that no critic would review. That was fixed in
`3bd3ae9`, the cap went from 5 to 7 rounds, and the pending change was reviewed as round 6.

## Round 1 · `45f6041` · REVISE

### Generator

> I added `GET /recipes/{id}/scaled?factor=2` in `main.py` and five tests in `test_main.py`. pytest passes (16 tests), and nothing is committed.
>
> **How scaling works**
> - Only the number at the start of an ingredient is scaled: "200 g flour" becomes "400 g flour". Whole numbers, decimals, fractions ("1/2") and mixed numbers ("1 1/2") all work.
> - The stored recipe isn't changed.
>
> **Choices I made that the task didn't specify**
> - **Left unchanged:** ingredients with no leading number ("salt to taste"), ranges ("2-3 eggs") and comma numbers ("1,000 g rice"), so nothing gets half-scaled or misread.
> - **Output format:** results are decimals rounded to two places, so "1/2 tsp" × 0.25 shows as "0.12 tsp". Very small amounts keep two significant digits instead of rounding to 0.
> - **Factor limits:** `factor` is required and must be greater than 0 and at most 1000; anything else returns 422. An unknown recipe returns 404.
>
> Units and plurals aren't adjusted, so doubling "1 egg" gives "2 egg".

### Critic

Scores: correctness 2, tests 3, clarity 4.

- **major** `main.py:106`: Mixed numbers written with a Unicode fraction or fraction slash are half-scaled, giving wrong amounts. With factor=2, '1½ cups milk' becomes '2½ cups milk' (should be 3), '1 ½ cups x' becomes '2 ½ cups x', '1 1⁄2 cup' becomes '2 1⁄2 cup', and '2⁄3 cup' becomes '4⁄3 cup'. Reproduce: python -c 'import main; from fractions import Fraction; print(main._scale_ingredient("1½ cups milk", Fraction(2)))'  
  *Fix:* Parse Unicode vulgar fractions and U+2044, both alone and after a whole number. Alternatively, leave such items completely unchanged by rejecting a following fraction character or '⁄' in the lookahead.
- **major** `main.py:108`: Other compound quantities and ranges are also half-scaled, although the comment at main.py:103 says ranges are never half-scaled. With factor=2: '1 and 1/2 cups' becomes '2 and 1/2 cups', '1 & 1/2 cups' becomes '2 & 1/2 cups', '2 or 3 eggs' becomes '4 or 3 eggs', '2~3 eggs' becomes '4~3 eggs', and '2 TO 3 eggs' becomes '4 TO 3 eggs'. Reproduce with _scale_ingredient(item, Fraction(2)).  
  *Fix:* Extend the rejection to 'and', '&', '+', 'or' and '~' when followed by a number, and match 'to' and 'or' case-insensitively. Alternatively, scale both parts correctly.
- **major** `main.py:129`: An oversized recipe id causes a 500: GET /recipes/1000000000000000000000000000000/scaled?factor=2 returns Internal Server Error because the id overflows SQLite's integer range inside get_recipe. The flaw already exists in GET /recipes/{id}, but the new endpoint exposes it too. Reproduce with TestClient(main.app, raise_server_exceptions=False).  
  *Fix:* Bound the path parameter, e.g. recipe_id: int = Path(le=2**63-1, ge=-2**63), or return 404 for out-of-range ids in get_recipe. Import FastAPI's Path under an alias, since pathlib.Path is already imported.
- **minor** `test_main.py:135`: No tests cover Unicode fractions, compound quantities joined by words or symbols, or an oversized recipe id, so all 16 tests pass despite the failures above.  
  *Fix:* Add HTTP API cases for '1½ cups', '1 and 1/2 cups', '2 or 3 eggs' and a 10**30 recipe id.

## Round 2 · `d0a2cd2` · APPROVE

### Generator

> I fixed all three major issues and the minor test gap; I didn't disagree with any of them. pytest passes (20 tests), and nothing is committed.
>
> - **Unicode fractions:** "½", "1½", "1 ½" and "1 1⁄2" are now scaled correctly, so "1½ cups" × 2 gives "3 cups". Forms I don't parse, such as superscript "¹⁄₂", are left unchanged.
> - **Compound quantities and ranges:** "and", "&", "+", "plus", "or", "to" (any case), "~" and dashes followed by a second amount now leave the ingredient unchanged. This also covers cases with one unit in between, such as "1 cup plus 2 tbsp", which the critic didn't list.
> - **Oversized recipe id:** it now returns 404. I put the check in `get_recipe`, so `GET /recipes/{id}` is fixed too.
> - **Tests and clarity:** I added HTTP tests for these cases, and split parsing and formatting into `_parse_quantity` and `_format_quantity`. The unknown-recipe test for scaling now uses a very large id, so a well-filled database won't break it.
>
> **Remaining limitation:** free-text ingredients can still be only partly scaled when the second amount is written another way. For example, "200 g (7 oz) flour" or "1 cup, plus 2 tbsp" would scale only the first number. Handling these properly would need structured quantity and unit fields, which is beyond this task.

### Critic

Scores: correctness 4, tests 4, clarity 4.

- **minor** `main.py:122`: Some less common compound quantities are still half-scaled. The second-amount check allows only one unit word before a joiner and needs a joiner. By reading the regex, with factor=2: '1 cup, plus 2 tbsp' gives '2 cup, plus 2 tbsp', '2 fl oz to 3 fl oz' gives '4 fl oz to 3 fl oz', '1 lb 2 oz' gives '2 lb 2 oz', and '200 g/7 oz flour' gives '400 g/7 oz flour'. These were not run, because the python -c probes needed approval. The four previous-round issues are fixed in the code, and the 20 tests pass, including those for the listed cases.  
  *Fix:* Leave the item unchanged when a second number followed by a known unit appears later in the leading quantity phrase. Alternatively, document that only the first amount is scaled in these forms.
- **minor** `main.py:112`: By reading the regex, a few unusual number spellings are not handled. '.5 cup' is returned unscaled. '1 / 2 cup' becomes '2 / 2 cup' and '1 000 g flour' becomes '2 000 g flour' at factor=2. These were not run.  
  *Fix:* Accept a leading-dot decimal and spaces around the fraction slash. Reject a following space-separated three-digit group.
- **minor** `test_main.py:168`: No test covers a comma before a joiner, multi-word units in ranges, dual units such as '200 g/7 oz' or '1 lb 2 oz', or a leading-dot decimal.  
  *Fix:* Add these to the HTTP tests once the intended behavior is decided.

## Round 3 · `2ed6aba` · APPROVE

### Generator

> I fixed all three minor issues. pytest passes (22 tests), and nothing is committed.
>
> - **Dual amounts:** "1 cup, plus 2 tbsp", "2 fl oz to 3 fl oz", "1 lb 2 oz", "200 g/7 oz" and "200 g (7 oz)" are now left unchanged instead of half-scaled.
> - **Number spellings:** ".5 cup", "1 / 2 cup" and "1 1 ⁄ 2 cups" are now scaled correctly. "1 000 g flour" is left unchanged.
> - **Tests:** two new HTTP tests cover these cases, including ones that should still scale, such as "200 g 70% chocolate" and "1 can (14 oz) tomatoes".
>
> Dual amounts are only detected when both use a unit from the list in `_UNIT`. An unlisted unit, or extra words between the two amounts, can still leave an ingredient partly scaled. The regex has also grown fairly dense, so I'd stop adding cases here. If more precision matters, store quantity and unit as separate fields.

### Critic

Scores: correctness 4, tests 4, clarity 4.

- **minor** `main.py:130`: A second amount is missed when two or more words sit between the first number and the joiner, so the line is half-scaled. With factor=2, '1 large egg plus 1 yolk' gives '2 large egg plus 1 yolk', '2 whole eggs + 2 yolks' gives '4 whole eggs + 2 yolks', and '1 heaped cup plus 2 tbsp flour' gives '2 heaped cup plus 2 tbsp flour'. All three were reproduced with `_scale_ingredient`. The previous round's examples are otherwise handled.  
  *Fix:* For the unambiguous additive joiners ('plus', '+'), leave the item unchanged if one followed by a number appears after up to a few words, not just one. Keep 'and' and 'to' as strict as they are now so that names containing them are still scaled. Add one of these cases to test_scaled_leaves_dual_amounts_unchanged.

## Round 4 · `70c326a` · REVISE

### Generator

> I fixed the remaining issue. "1 large egg plus 1 yolk", "2 whole eggs + 2 yolks" and "1 heaped cup plus 2 tbsp flour" are now left unchanged instead of half-scaled.
>
> "plus" and "+" are now detected up to four words after the first number. "and", "or" and "to" work as before, so ingredient names containing them still scale. I added all three examples to the dual-amounts test. pytest passes (22 tests), and nothing is committed.
>
> An added amount more than four words away, or after other punctuation such as brackets, can still be partly scaled. That is a limit of parsing free text, and I wouldn't extend the regex further for it.

### Critic

Scores: correctness 2, tests 4, clarity 4.

- **major** `main.py:130`: The previous round's issue is fixed: all three 'plus'/'+' examples are now left unchanged and are tested. But the new _ADDED_AMOUNT pattern backtracks badly on a long run of letters. In `(?:\s*word\.?){0,4}`, the `\s*` can match nothing, so one word can be split into up to four 'words' in a very large number of ways. A short ingredient that a user can store then ties up the server on every /scaled request. Reproduce: run `_scale_ingredient('1 ' + 'a'*n, Fraction(2))` for n = 50, 100, 200 and 400 in one `python -c`. It had not finished after more than 120 s and I stopped it. I did not get timings for each size.  
  *Fix:* Make each word match whole so it cannot be split: require a non-letter before it and add `(?![^\W\d_])` after it (still allowing '2eggs'). Add a test through the API with a long single word, for example '1 ' + 'a'*2000, that completes quickly.
- **major** `main.py:125`: Matching time also grows with the square of the length of a whitespace run, because of adjacent `\s*,?\s*` (and an optional group between two `\s*`) in _JOINED_AMOUNT and _ADDED_AMOUNT. Reproduce: POST a recipe with the ingredient '1' + ' '*n + 'x', then GET /scaled?factor=2. It took 0.33 s at n=2500, 1.24 s at 5000, 4.82 s at 10000 and 20.96 s at 20000. In isolation at n=5000, _JOINED_AMOUNT took 0.73 s and _ADDED_AMOUNT 0.4 s.  
  *Fix:* Replace `\s*,?\s*` with `\s*(?:,\s*)?` in both patterns, and do the same for `\s*[,/(]?\s*` in _DUAL_AMOUNT. Check that the optional unit or word group does not leave two `\s*` next to each other when it is skipped. Add a test with a long whitespace run.

## Round 5 · `f8188c7` · REVISE

### Generator

> I fixed both major issues, and both slowdowns are gone. pytest passes (23 tests), and the new long-input test takes 0.05 s. Nothing is committed.
>
> - **Long words:** each word is now matched whole, so it can't be split into smaller pieces in many different ways.
> - **Long runs of spaces:** I rewrote the patterns so two optional whitespace matches never sit next to each other.
> - **A third case the critic didn't list:** the `re.sub` in `_parse_quantity` would also slow down badly on long space runs. I replaced it with a split and join.
> - **Test:** it sends 20,000-character words, hyphen and dot chains, and space runs through the API, and requires a response in under 5 s.
>
> These bugs came from the regex I kept extending to catch more compound amounts. The test covers the input shapes I could think of, which doesn't prove there are no other slow ones. There is also no length limit on ingredients. Adding one to `RecipeIn` would be a sensible extra safeguard, but it changes what `POST /recipes` accepts, so I left that for you to decide.

### Critic

Scores: correctness 3, tests 4, clarity 4.

- **major** `main.py:142`: A leading number that is part of the ingredient's name or size, not a quantity, is still multiplied. This corrupts ingredients that have no quantity. With factor 2: '2% milk' -> '4% milk', '70% dark chocolate' -> '140% dark chocolate', '100% maple syrup' -> '200% maple syrup', '5-spice powder' -> '10-spice powder', '7-Up soda' -> '14-Up soda', '00 flour' -> '0 flour', '1-inch piece ginger' -> '2-inch piece ginger', '9-inch pie crust' -> '18-inch pie crust'. Reproduce: python -c 'from fractions import Fraction; from main import _scale_ingredient as s; print([s(i, Fraction(2)) for i in ["2% milk","5-spice powder","00 flour","1-inch piece ginger"]])'. The two previous issues (slow matching on long letter runs and long whitespace runs) are fixed: probes at n=20000 each took under 0.02 s.  
  *Fix:* Leave the item unchanged when the matched number is followed by '%' (optionally after spaces) or by a hyphen and a letter ('5-spice', '7-Up', '1-inch'), or when it starts with a redundant zero ('00', '000', but not '0.5' or '0'). Add these examples to an API test, and check that '200 g 70% chocolate' and '100g sugar' are still scaled.

## Round 6 · `9752a19` · APPROVE

### Generator

> I fixed the major issue: numbers that are part of an ingredient's name or size are no longer multiplied. pytest passes (25 tests), and nothing is committed.
>
> These are now left unchanged:
> - **Percentages:** "2% milk", "70 % dark chocolate".
> - **Hyphenated names and sizes:** "5-spice powder", "7-Up soda", "9-inch pie crust".
> - **Redundant leading zeros:** "00 flour", "000 flour".
>
> "200 g 70% chocolate", "100g sugar" and "0.5 cup oil" still scale, and both groups are tested through the API.
>
> The same problem remains when a size has no hyphen: "9 inch pie crust" becomes "18 inch pie crust" when doubled. A hyphenated unit such as "200-gram can" is now also left unscaled.
>
> Each review round has turned up new free-text cases, and that is likely to continue. If the loop is still running, I'd stop it here by documenting that only simple "quantity unit ingredient" lines are reliably scaled, as the task assumes. Anything beyond that calls for separate quantity and unit fields.

### Critic

Scores: correctness 4, tests 5, clarity 4.

No open issues.

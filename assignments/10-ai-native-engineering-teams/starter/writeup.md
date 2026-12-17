# Week 10 writeup: one gateway, two routes, measured

**Gateway:** LiteLLM 1.114.0 in-process, with every call going through `call_model()`.
**Models:** three local Ollama models on a laptop RTX 4050 (6 GB): `llama3.2:1b`,
`llama3.2:3b` and `llama3.1:8b`. The 8B model doesn't fit entirely in 6 GB, so Ollama runs part
of it on the CPU, and its latency reflects that.
**Secrets:** none needed, none committed. Every model id comes from an environment variable,
so a hosted provider can be swapped in with its key exported in the shell.

## 1. Routing and fallback

| Task | Primary | Fallback | Timeout | `max_tokens` |
|---|---|---|---|---|
| easy (sentiment) | `ollama/llama3.2:3b` | `ollama/llama3.2:1b` | 30 s | 5 |
| hard (bug explanation) | `ollama/llama3.1:8b` | `ollama/llama3.2:3b` | 120 s | 400 |

- **`route(task, prompt)`** looks up the rule in `ROUTES` and raises on an unknown task. It
  logs model, latency, tokens and cost for every request.
- **`call_model()`** calls LiteLLM with `num_retries=0`, so the fallback *is* the retry policy.
  On any exception, including a timeout, it calls the route's fallback once.
- **Loop guard:** the fallback call runs with `fallback=None`, and a model is never its own
  fallback. One failure can't become a chain. The easy route has a separate fallback because
  its primary is the same 3B model the hard route falls back to.

**Fallback, demonstrated** (`results/run_log.txt`):

| Case | Primary | Error | Answered by | Latency |
|---|---|---|---|---|
| missing model | `ollama/no-such-model` | `NotFoundError: model 'no-such-model' not found` | `llama3.2:1b` | 3.50 s |
| timeout | `llama3.1:8b`, timeout 0.05 s | `litellm.Timeout: Read timed out` | `llama3.2:3b` | 0.15 s |

## 2. Results: 10 inputs per task on every model (60 measured calls)

Latency is wall-clock time per request, after one unmeasured warm-up call per model.
**Measured cost is $0** for every call, since all three models run locally (`cost_usd` in
`results/calls.csv`). To compare with hosted models, each call is also priced at the same
token counts on a hosted model of similar size, using LiteLLM's price table:
1B ≈ `gpt-4.1-nano` ($0.10 / $0.40 per M tokens in/out), 3B ≈ `gpt-4.1-mini` ($0.40 / $1.60),
8B ≈ `gpt-4.1` ($2.00 / $8.00). That pairing is my assumption, so treat the dollar figures
as relative, not as a bill.

| Task | Model | Median latency | Quality | Projected $ / request | Avg tokens in / out |
|---|---|---|---|---|---|
| easy | 1B | 0.02 s | 7/10 | $0.0000058 | 50 / 2 |
| **easy** | **3B (policy)** | **0.05 s** | **9/10** | **$0.0000239** | 50 / 2 |
| easy | 8B | 0.19 s | 10/10 | $0.0000864 | 35 / 2 |
| hard | 1B | 1.97 s | 4/10 | $0.0001132 | 59 / 268 |
| hard | 3B | 3.93 s | 7/10 | $0.0005072 | 59 / 302 |
| **hard** | **8B (policy)** | **17.25 s** | **9/10** | **$0.0025494** | 44 / 308 |

How quality was judged:
- **Easy:** the first word of the reply must equal the gold label. The 1B model misses all
  three *neutral* reviews; the 3B model misses one (`Does what it says. Nothing more, nothing
  less.` → `Positive`).
- **Hard:** I graded all 30 explanations by hand (`results/manual_grades.csv`): does it name
  the real bug, and does the fix fix it? I started with a keyword check. It agreed on the totals
  but disagreed on individual answers in both directions. It failed a correct "bare
  `except` hides errors" answer, and passed a 1B answer that blamed f-string quoting and never
  mentioned SQL injection. The 8B model's one miss (#3) is subtle: its "fix" `sum(xs[1:])`
  keeps the original bug of skipping the first element.

At temperature 0 a second full run gave the same 60 outputs, so the quality numbers are
repeatable. Latency varies slightly between runs.

## 3. Recommended policy and projected savings

**Policy: easy → 3B, hard → 8B, fallback one size down.**
- **Easy on 3B, not 1B.** The 1B model is 4× cheaper but systematically fails the neutral
  class, which is not acceptable for a label. The 3B model keeps 9/10 at about a quarter of the
  8B model's projected cost, and is about 4× faster (median 0.05 s vs 0.19 s).
- **Hard stays on 8B.** The 3B model is 4.4× faster and 80% cheaper, but two of its three
  misses are *confidently wrong*: "`range(1, 0)` raises `ValueError`", "lambdas can't see
  outer variables". A wrong bug explanation costs a developer more than the $0.002 saved.

**Savings vs. "always use the strong model"** (projected, per 1,000 requests):

| Traffic mix | Always 8B | Policy | Saving |
|---|---|---|---|
| 50% easy / 50% hard | $1.318 | $1.287 | **2.4%** |
| 90% easy / 10% hard | $0.333 | $0.277 | **16.9%** |
| (not recommended) hard on 3B too, 50/50 | $1.318 | $0.266 | 79.8% at 7/10 quality |

**Routing the easy task saves little money here**, because sentiment replies are about two
tokens long. 99% of the spend (at a 50/50 mix) is the hard task's ~300 output tokens. The real gain from the
easy route is **latency**: the 3B model answers about 4× faster. The money is in the hard
route, and the only way to cut it without losing quality is to change the work, not the
model: a tighter `max_tokens` (one of the 10 hard replies hit the 400 cap), a prompt that
asks for the bug and fix without a tutorial, or caching repeated questions. If the traffic
were mostly easy tasks, the routing saving would grow toward 17%.

## 4. What I learned

Putting one function between the app and every model turned model choice into configuration.
Measuring, swapping a tier, and adding a fallback took no changes to the two task functions.
The measurement changed my plan twice. I first routed the easy task to the 1B model, and the
data showed it never says "neutral". And the cost model showed that routing the cheap task
barely moves the bill, while output length on the expensive task is what matters. Quality had to
be checked by a person: an automatic keyword grader agreed with me on totals and was wrong on
individual answers. A team running this for real would want the gateway to log quality
signals next to latency and cost. And a local fallback can't save you when the whole Ollama
server is down. Real resilience needs a fallback on a *different* provider, which this design
allows by setting `FALLBACK_MODEL` to a hosted model id.

"""Measure the routing policy: 10 inputs per task, latency, cost and a rough quality score.

Runs, in order:
  policy        easy -> EASY_MODEL, hard -> HARD_MODEL, through route()
  alternative   each task on each of the other two model sizes, through call_model()
  fallback      a missing model and a timeout, both rescued by the route's fallback

Each model gets one warm-up call first, so latencies don't include loading it into memory.
Writes results/calls.csv (one row per call) and prints a summary table.

Run:  python measure.py
"""

import csv
import statistics
from pathlib import Path

import gateway_app as gw

REVIEWS = [  # (review, expected label)
    ("Arrived broken and support never answered my emails.", "negative"),
    ("Exactly as described, fast delivery, would buy again.", "positive"),
    ("It's a phone case. It fits the phone.", "neutral"),
    ("I wanted to love it, but the battery dies by noon.", "negative"),
    ("Not bad at all, better than I expected for the price.", "positive"),
    ("Delivered on Tuesday in a brown box.", "neutral"),
    ("Worst purchase this year. Returned it the same day.", "negative"),
    ("My kids use it every day and it still looks new.", "positive"),
    ("Does what it says. Nothing more, nothing less.", "neutral"),
    ("Great, another charger that stops working after a week.", "negative"),
]

BUGS = [  # (code, words a correct explanation must use; any one counts)
    ("def avg(xs): return sum(xs) / len(xs)", ["empty", "zero"]),
    ("def add(item, items=[]):\n    items.append(item)\n    return items", ["mutable", "shared"]),
    (
        "def total(xs):\n    t = 0\n    for i in range(1, len(xs)):\n"
        "        t += xs[i]\n    return t",
        ["first element", "index 0", "skips the first", "range(len(xs))"],
    ),
    ('def is_admin(name):\n    return name is "admin"', ["==", "identity"]),
    ("def percent(part, whole):\n    return part // whole * 100", ["floor", "integer division"]),
    (
        "def drop_negatives(xs):\n    for x in xs:\n        if x < 0:\n            xs.remove(x)\n"
        "    return xs",
        ["while iterating", "skip", "copy"],
    ),
    ("handlers = [lambda: print(i) for i in range(3)]", ["late binding", "closure", "i=i"]),
    (
        "def load(path):\n    try:\n        return open(path).read()\n    except:\n        pass",
        ["bare except", "swallow", "silently", "returns none"],
    ),
    (
        "def find(cur, name):\n    cur.execute(f\"SELECT * FROM users WHERE name = '{name}'\")",
        ["injection", "parameter"],
    ),
    ("def same(a, b):\n    return a + 0.1 == b + 0.1", ["floating", "precision", "isclose"]),
]

SENTIMENT = "Reply with one word (positive/negative/neutral): {}"
EXPLAIN = "Explain the bug in this code and suggest a fix:\n{}"


def label(text: str) -> str:
    words = text.lower().replace(".", " ").replace("*", " ").split()
    return words[0] if words else ""


def correct(task: str, text: str, expected) -> bool:
    if task == "easy":
        return label(text) == expected
    return any(word in text.lower() for word in expected)


def run(config: str, task: str, model: str | None, items) -> list[dict]:
    rows = []
    template = SENTIMENT if task == "easy" else EXPLAIN
    for i, (item, expected) in enumerate(items, 1):
        prompt = template.format(item)
        if model is None:  # the policy itself, through the gateway
            gw.route(task, prompt)
            reply = gw.LOG[-1]
        else:
            rule = gw.ROUTES[task]
            reply = vars(
                gw.call_model(model, prompt, rule["timeout"], rule["max_tokens"], fallback=None)
            )
        rows.append(
            {
                "config": config,
                "task": task,
                "input": i,
                "model": reply["model"],
                "latency_s": round(reply["latency_s"], 3),
                "prompt_tokens": reply["prompt_tokens"],
                "completion_tokens": reply["completion_tokens"],
                "cost_usd": reply["cost_usd"],
                "projected_usd": reply["projected_usd"],
                "correct": correct(task, reply["text"], expected),
                "fell_back": reply["fell_back"],
                "output": reply["text"],
            }
        )
        print(
            f"{config:<10} {task} #{i:<2} {reply['model']:<20} {reply['latency_s']:6.2f}s "
            f"{'ok ' if rows[-1]['correct'] else 'MISS'} {reply['text'][:60]!r}"
        )
    return rows


def summary(rows: list[dict]) -> None:
    print("\n| config | task | model | median s | p90 s | correct | proj. $ / req | proj. $ / 10 |")
    print("|---|---|---|---|---|---|---|---|")
    groups = {}
    for r in rows:
        groups.setdefault((r["config"], r["task"], r["model"]), []).append(r)
    for (config, task, model), rs in groups.items():
        lat = sorted(r["latency_s"] for r in rs)
        p90 = lat[min(len(lat) - 1, round(0.9 * (len(lat) - 1)))]
        cost = sum(r["projected_usd"] for r in rs)
        print(
            f"| {config} | {task} | {model} | {statistics.median(lat):.2f} | {p90:.2f} | "
            f"{sum(r['correct'] for r in rs)}/{len(rs)} | {cost / len(rs):.6f} | {cost:.5f} |"
        )


if __name__ == "__main__":
    models = ["ollama/llama3.2:1b", "ollama/llama3.2:3b", "ollama/llama3.1:8b"]
    for model in models:
        gw.call_model(model, "Say OK.", 300, 5, fallback=None)  # warm-up, not measured
    rows = []
    rows += run("policy", "easy", None, REVIEWS)
    rows += run("policy", "hard", None, BUGS)
    for task, items in [("easy", REVIEWS), ("hard", BUGS)]:
        for model in models:
            if model != gw.ROUTES[task]["model"]:
                rows += run("alternative", task, model, items)

    # Fallback: a model that doesn't exist, and a timeout far too short to answer in.
    for name, task, model, timeout in [
        ("missing model", "easy", "ollama/no-such-model", 30),
        ("timeout", "hard", gw.HARD_MODEL, 0.05),
    ]:
        fallback = gw.ROUTES[task]["fallback"]
        reply = gw.call_model(model, SENTIMENT.format(REVIEWS[1][0]), timeout, 5, fallback)
        print(
            f"\nfallback ({name}): primary={model} answered_by={reply.model} "
            f"fell_back={reply.fell_back} latency={reply.latency_s:.2f}s "
            f"text={reply.text!r}\n  error: {reply.error}"
        )

    Path("results").mkdir(exist_ok=True)
    with open("results/calls.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary(rows)

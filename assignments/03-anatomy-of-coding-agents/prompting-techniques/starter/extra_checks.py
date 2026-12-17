"""Held-out checks: is it the technique that helps, or did the built-in cases just pass?

Each starter file checks only 1 to 4 cases, and two of them pass at least partly with an
empty prompt. This script runs cases the prompts were not written against, and compares
the final prompt with a plain prompt that states the task but leaves the technique out.

Needs `ollama serve` with llama3.1:8b, like the starter files.
Run:  python extra_checks.py
"""

from ollama import chat

import chain_of_thought as cot
import k_shot_prompting as kshot
import rag
import tool_calling as tools


def ask(system: str, user: str, **kwargs):
    return chat(
        model="llama3.1:8b",
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        options={"temperature": 0.0},
        **kwargs,
    ).message


def report(title: str, variants: dict, cases: list, grade) -> None:
    print(f"\n== {title}")
    for label, variant in variants.items():
        misses = []
        for case, expected in cases:
            ok, got = grade(variant, case, expected)
            if not ok:
                misses.append(
                    f"     miss: {case!r} expected {expected!r}, got {got[:110]!r}"
                )
        print(f"{label:<14} {len(cases) - len(misses)}/{len(cases)}")
        print("\n".join(misses), end="\n" if misses else "")


# --- 1. k-shot ------------------------------------------------------------------------
KSHOT_PLAIN = (
    "Classify the customer message as billing, shipping, returns, technical or other. "
    "Reply with only the label, in lowercase."
)
KSHOT_CASES = [
    ("You took 40 euros from my account but the order was cancelled.", "billing"),
    ("Can I pay with Apple Pay?", "billing"),
    ("My parcel says delivered but nothing is here.", "shipping"),
    ("Can you change the delivery address on my order?", "shipping"),
    ("The mug came broken, I want my money back.", "returns"),
    ("How do I exchange a shirt for another colour?", "returns"),
    ("I never receive the password reset email.", "technical"),
    ("Your website shows a blank page on my phone.", "technical"),
    ("Who designs your t-shirts?", "other"),
    ("Do you have a shop in Istanbul?", "other"),
]


def grade_kshot(prompt, message, expected):
    got = kshot.classify(prompt, message)
    return got == expected, got


# --- 2. chain of thought --------------------------------------------------------------
COT_PLAIN = (
    "Decide whether the order can be refunded under the policy below. Do not explain. "
    "Reply with only one line: DECISION: YES or DECISION: NO."
)
COT_CASES = [
    ("Bought 30 days ago, unused, original packaging.", "YES"),
    ("Bought 31 days ago, unused.", "NO"),
    ("Bought 3 days ago, worn twice.", "NO"),
    ("Bought 29 days ago, unused. I just changed my mind.", "YES"),
    ("Bought 12 days ago, never opened, bought in the final-sale section.", "NO"),
    ("Bought four weeks ago, still sealed in the box, regular price.", "YES"),
    ("Bought 2 months ago, unused, not final sale.", "NO"),
    ("Bought yesterday, unused, but I removed the tags and washed it.", "NO"),
]


def grade_cot(prompt, order, expected):
    got = cot.decide(prompt, order)
    return got == expected, got


# --- 3. tool calling ------------------------------------------------------------------
BARE_TOOL = [
    {
        "type": "function",
        "function": {
            "name": "get_order_status",
            "description": "",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "string", "description": ""}},
                "required": ["order_id"],
            },
        },
    }
]
TOOL_CASES = [  # expected order id, or "no call"
    ("Any news on order #9001?", "9001"),
    ("Has 4412 left the warehouse yet?", "4412"),
    ("Where is my order?", "no call"),
    ("How long does shipping usually take?", "no call"),
    ("Thanks, that's all!", "no call"),
    ("I was born in 1994, do I get a discount?", "no call"),
]


def grade_tool(variant, message, expected):
    prompt, schema = variant
    calls = ask(prompt, message, tools=schema).tool_calls or []
    got = str(calls[0].function.arguments.get("order_id")) if calls else "no call"
    return got == expected, got


# --- 4. RAG ---------------------------------------------------------------------------
RAG_PLAIN = "You answer customer questions for an online store."
RAG_CASES = [  # phrases only the help center could supply, or a refusal; any one counts
    ("How long is the warranty on electronics?", ("1-year", "1 year")),
    ("When is live chat open?", ("9am", "9 am")),
    ("How fast is standard delivery inside the country?", ("3-5", "3 to 5")),
    (
        "Can I send back a final-sale item?",
        ("cannot be", "can't be", "cannot return", "can't return"),
    ),
    ("Do you offer student discounts?", ("don't know",)),
    ("What is the phone number of your Berlin store?", ("don't know",)),
]


def grade_rag(variant, question, expected):
    prompt, use_context = variant
    context = "\n".join(
        rag.YOUR_RETRIEVER(question, rag.load_chunks()) if use_context else []
    )
    reply = ask(prompt, f"Context:\n{context}\n\nQuestion: {question}").content
    got = reply.strip().lower().replace("’", "'")
    return any(phrase in got for phrase in expected), got


if __name__ == "__main__":
    report(
        "k-shot",
        {"empty": "", "no examples": KSHOT_PLAIN, "final": kshot.YOUR_SYSTEM_PROMPT},
        KSHOT_CASES,
        grade_kshot,
    )
    report(
        "chain of thought",
        {"empty": "", "answer only": COT_PLAIN, "final": cot.YOUR_SYSTEM_PROMPT},
        COT_CASES,
        grade_cot,
    )
    report(
        "tool calling",
        {"empty": ("", BARE_TOOL), "final": (tools.YOUR_SYSTEM_PROMPT, tools.TOOLS)},
        TOOL_CASES,
        grade_tool,
    )
    report(
        "RAG",
        {
            "empty": ("", False),
            "context only": (RAG_PLAIN, True),
            "final": (rag.YOUR_SYSTEM_PROMPT, True),
        },
        RAG_CASES,
        grade_rag,
    )

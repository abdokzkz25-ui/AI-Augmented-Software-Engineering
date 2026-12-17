"""RAG — policy-grounded answers.

Task: answer a customer question using ONLY the retrieved help-center text. If the
answer isn't in the docs, the model must say it doesn't know (don't hallucinate).

Fill in YOUR_SYSTEM_PROMPT and YOUR_RETRIEVER.
Run:  python rag.py
"""
import os

from ollama import chat

MODEL = "llama3.1:8b"
DATA = os.path.join(os.path.dirname(__file__), "data", "help_center.txt")


def load_chunks() -> list[str]:
    with open(DATA, encoding="utf-8") as f:
        # one chunk per non-empty line
        return [line.strip() for line in f if line.strip()]


STOPWORDS = set(
    "a about an and any are as at be by can could did do does for from get got had has have "
    "how i if in is it long many may me much my need of on or our s should t take that the "
    "there they this to us was we what when where which who why will with would you your".split()
)


def _keywords(text: str) -> set[str]:
    words = "".join(ch if ch.isalnum() else " " for ch in text.lower()).split()
    return {w for w in words if w not in STOPWORDS}


def _same_word(a: str, b: str) -> bool:
    """Match word forms: return/returns, ship/shipping, internationally/international."""
    short, long = sorted((a, b), key=len)
    return a == b or (len(short) >= 4 and long.startswith(short))


def YOUR_RETRIEVER(question: str, chunks: list[str]) -> list[str]:
    """Return up to three chunks that share keywords with the question, best first."""
    wanted = _keywords(question)
    scored = []
    for chunk in chunks:
        words = _keywords(chunk)
        score = sum(any(_same_word(w, c) for c in words) for w in wanted)
        if score:
            scored.append((score, chunk))
    scored.sort(key=lambda pair: pair[0], reverse=True)  # stable: ties keep file order
    return [chunk for _, chunk in scored[:3]]


YOUR_SYSTEM_PROMPT = """\
You answer customer questions for an online store.

Use ONLY the text under "Context:" in the user's message. It is everything you know about
this store.

- If the context answers the question, answer in one or two sentences and keep its exact
  numbers and wording, for example "30 days".
- If the context is empty or does not contain the answer, reply exactly:
  I don't know. Please contact our support team.
- Never use general knowledge, and never guess what a store would usually do.
"""

CASES = [
    ("How long do I have to return an item?", ["30 days"]),
    ("Do you ship internationally?", ["international"]),
    ("What's your CEO's home address?", ["don't know", "do not know", "not sure", "cannot"]),
]


def answer(question: str) -> str:
    context = "\n".join(YOUR_RETRIEVER(question, load_chunks()))
    resp = chat(
        model=MODEL,
        messages=[
            {"role": "system", "content": YOUR_SYSTEM_PROMPT},
            {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {question}"},
        ],
        options={"temperature": 0.0},
    )
    return resp.message.content.strip().lower()


def run() -> bool:
    passed = 0
    for question, needles in CASES:
        got = answer(question)
        ok = any(n.lower() in got for n in needles)
        passed += ok
        print(f"[{'PASS' if ok else 'FAIL'}] {question!r} -> {got[:80]!r}")
    print(f"{passed}/{len(CASES)} correct")
    return passed == len(CASES)


if __name__ == "__main__":
    run()

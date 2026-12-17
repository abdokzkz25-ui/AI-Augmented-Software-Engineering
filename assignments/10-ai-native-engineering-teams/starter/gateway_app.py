"""AI-Native Teams — gateway + routing for Week 10.

Two LLM tasks of different difficulty, both routed through ONE gateway function, so models
are chosen, timed, logged and swapped in one place. The defaults are the policy chosen from
the measurements in writeup.md: the easy task on a 3B model, the hard task on an 8B model,
and each route with its own fallback.

Uses LiteLLM (https://docs.litellm.ai) as the gateway. All three default models run locally
on Ollama, so the measured cost is $0. Each call also records what the same tokens would
cost on a comparable hosted model, using LiteLLM's built-in price table.

Setup:
    pip install -r requirements.txt
    ollama pull llama3.2:1b && ollama pull llama3.2:3b && ollama pull llama3.1:8b
Configure (optional; no keys are needed for the defaults, and none are stored here):
    export EASY_MODEL=ollama/llama3.2:3b EASY_FALLBACK_MODEL=ollama/llama3.2:1b
    export HARD_MODEL=ollama/llama3.1:8b FALLBACK_MODEL=ollama/llama3.2:3b
    # A hosted model works too, e.g. FALLBACK_MODEL=gpt-4.1-mini with OPENAI_API_KEY set.
Run:
    python gateway_app.py
"""

import os
import time
from dataclasses import dataclass

import litellm

EASY_MODEL = os.environ.get("EASY_MODEL", "ollama/llama3.2:3b")  # cheap/fast
HARD_MODEL = os.environ.get("HARD_MODEL", "ollama/llama3.1:8b")  # stronger
FALLBACK_MODEL = os.environ.get("FALLBACK_MODEL", "ollama/llama3.2:3b")  # if HARD_MODEL fails
# The easy task's fallback must differ from EASY_MODEL, or a failure would have nowhere to go.
EASY_FALLBACK_MODEL = os.environ.get("EASY_FALLBACK_MODEL", "ollama/llama3.2:1b")

# Per-task routing rules: which model, what to fall back to, how long to wait, how much it
# may write.
ROUTES = {
    "easy": {"model": EASY_MODEL, "fallback": EASY_FALLBACK_MODEL, "timeout": 30, "max_tokens": 5},
    "hard": {"model": HARD_MODEL, "fallback": FALLBACK_MODEL, "timeout": 120, "max_tokens": 400},
}

# Hosted models of similar size, for projecting what the same traffic would cost.
HOSTED_EQUIVALENT = {
    "ollama/llama3.2:1b": "gpt-4.1-nano",
    "ollama/llama3.2:3b": "gpt-4.1-mini",
    "ollama/llama3.1:8b": "gpt-4.1",
}


@dataclass
class Reply:
    text: str
    model: str  # the model that actually answered
    latency_s: float  # including any failed attempt before a fallback
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float  # what this call cost; $0 for local models
    projected_usd: float  # the same tokens on the hosted equivalent
    fell_back: bool = False
    error: str = ""  # why the primary failed, when fell_back is True


LOG: list[dict] = []  # one entry per routed request, for measurement


def _cost(model: str, response) -> float:
    try:
        return float(litellm.completion_cost(completion_response=response, model=model))
    except Exception:  # no price known for this model (e.g. local)
        return 0.0


def _projected(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    hosted = HOSTED_EQUIVALENT.get(model, model)
    try:
        prompt_cost, completion_cost = litellm.cost_per_token(
            model=hosted, prompt_tokens=prompt_tokens, completion_tokens=completion_tokens
        )
    except Exception:  # no hosted price to project with
        return 0.0
    return prompt_cost + completion_cost


def call_model(
    model: str,
    prompt: str,
    timeout: float = 60,
    max_tokens: int | None = None,
    fallback: str | None = FALLBACK_MODEL,
) -> Reply:
    """Single choke point for all model calls: call, time, price, and fall back here.

    On any error or timeout the request is retried ONCE on `fallback`. The retry itself
    runs with fallback=None, and a model is never its own fallback, so a failure can't loop.
    """
    started = time.perf_counter()
    try:
        resp = litellm.completion(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            timeout=timeout,
            max_tokens=max_tokens,
            temperature=0,
            num_retries=0,  # the fallback is the retry policy
        )
    except Exception as exc:  # any provider failure triggers the fallback
        if fallback is None or fallback == model:
            raise
        reply = call_model(fallback, prompt, 120, max_tokens, fallback=None)
        reply.latency_s = time.perf_counter() - started
        reply.fell_back = True
        reply.error = f"{type(exc).__name__}: {str(exc)[:120]}"
        return reply
    usage = resp.usage
    return Reply(
        text=(resp.choices[0].message.content or "").strip(),
        model=model,
        latency_s=time.perf_counter() - started,
        prompt_tokens=usage.prompt_tokens,
        completion_tokens=usage.completion_tokens,
        cost_usd=_cost(model, resp),
        projected_usd=_projected(model, usage.prompt_tokens, usage.completion_tokens),
    )


def route(task: str, prompt: str) -> str:
    """Pick the model for the task: EASY_MODEL for "easy", HARD_MODEL for "hard"."""
    if task not in ROUTES:
        raise ValueError(f"unknown task {task!r}; expected one of {sorted(ROUTES)}")
    rule = ROUTES[task]
    reply = call_model(
        rule["model"], prompt, rule["timeout"], rule["max_tokens"], fallback=rule["fallback"]
    )
    LOG.append({"task": task, "routed_to": rule["model"], **vars(reply)})
    note = f" (fell back from {rule['model']}: {reply.error})" if reply.fell_back else ""
    print(f"[{task}] model={reply.model} latency={reply.latency_s:.2f}s{note}")
    return reply.text


# --- The two tasks -----------------------------------------------------------------
def classify_sentiment(review: str) -> str:  # EASY
    return route("easy", f"Reply with one word (positive/negative/neutral): {review}")


def explain_bug(code: str) -> str:  # HARD
    return route("hard", f"Explain the bug in this code and suggest a fix:\n{code}")


if __name__ == "__main__":
    print(classify_sentiment("This product totally changed my morning routine!"))
    print(explain_bug("def avg(xs): return sum(xs) / len(xs)  # crashes on []"))

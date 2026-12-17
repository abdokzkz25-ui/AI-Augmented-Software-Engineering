# Week 3 writeup: prompting techniques for a support desk

**Model:** `llama3.1:8b` through Ollama 0.40.23, on a laptop RTX 4050 (6 GB; the model ran
25% CPU / 75% GPU), temperature 0, as the starter files set it.
**Checks:** all four built-in checks pass: k-shot 4/4, chain of thought 3/3, tool calling
PASS, RAG 3/3. Only the `TODO` parts were edited.

The built-in checks are small, and two of them pass at least partly with an **empty**
prompt. Tool calling passes outright, and RAG passed 2/3 with an empty retriever because the
model invented an answer that happened to contain "30 days". So I added `extra_checks.py`,
held-out cases the prompts were not written against. It compares the final prompt with an
empty one and with a plain prompt that states the task but leaves the technique out. Results
are in `extra_checks_output.txt`:

| Technique | Empty prompt | Plain prompt, no technique | Final prompt |
|---|---|---|---|
| k-shot (10 tickets) | 0/10 | 9/10 | **10/10** |
| Chain of thought (8 orders) | 0/8 | 8/8 | **8/8** |
| Tool calling (6 messages) | 2/6 | — | **3/6** |
| RAG (6 questions) | 1/6 | 4/6 | **5/6** |

---

## 1. K-shot prompting: ticket classification

**Final prompt:** label definitions, seven labeled examples (one per label, plus a second
`returns` and `technical` example for the confusable cases), then *"Do not answer it. Output
only the label."* The examples are new sentences, not copies of the test cases.
Full text: `YOUR_SYSTEM_PROMPT` in `k_shot_prompting.py`.

**Sample:** `"Can I pay with Apple Pay?"` → `billing`. The plain prompt answered `other`.

**What I learned:** With no prompt, the model *answers* the customer ("I'm so sorry to hear
that…"), so 0/10. Just naming the labels fixes the format, and examples fix the boundaries:
payment-method questions belong to `billing` because an example and the definition say so.

## 2. Chain of thought: refund eligibility

**Final prompt:** four numbered steps (days vs. the 30-day limit, condition, final sale,
"all three must pass"), then *"write the decision as the very last line, with nothing after
it"*, giving the two allowed forms. Full text in `chain_of_thought.py`.

**Sample:**
```text
Bought 45 days ago, unused.
1. Days: 45 is greater than 30, so the order is outside the 30-day limit.
2. Condition: the item is unused and in original condition.
3. Final sale: no mention of final sale, so it is not a final-sale item.
4. Conclusion: since the order is outside the 30-day limit, the answer is NO.

DECISION: NO
```

**What I learned:** The empty prompt failed every case on *format*: the model wrote
reasoning but never ended on `DECISION:`. On accuracy, the reasoning did not beat a plain
"answer only" prompt here, 8/8 for both, even on `four weeks ago`, 30 vs. 31 days, and
`washed it`. With a three-rule policy, an 8B model doesn't need the steps. What chain of
thought did add is an audit trail: each step can be checked, and step 3's rule ("if the order
does not mention final sale, it is not") is visible instead of implied.

## 3. Tool calling: order lookup

**Final prompt:** the tool description says *when* to call it ("asks where an order is … AND
the message contains an order number. Do not call it for general questions"). The parameter
description says *what* to pass ("exactly as the customer wrote it … Never guess or invent
one"). The system prompt covers the no-number case and the reply format.

**Sample:** `"Hi, can you check on order 4412 for me?"` → `get_order_status({"order_id":
"4412"})` → tool returns `shipped, arriving Friday` → model replies *"So your order 4412 has
shipped and is expected to arrive on Friday."*

**What I learned:** The built-in check passes with an empty prompt, because the hard part is
knowing when **not** to call the tool. The prompts fixed two of the four held-out misses. For
"Where is my order?" the empty prompt invented `order_id="your_order_id"`; the final one asks
for the number. For "I was born in 1994" the empty prompt passed `1994` as an order id; the
final one no longer invents an id. But llama3.1:8b still *calls* the tool, with an empty or
`None` id, on "Thanks, that's all!" and general questions, whatever the prompt says. The code
around the model has to validate tool arguments, because the prompt can't guarantee it.

## 4. RAG: answers grounded in the help center

**Retriever:** lowercase, drop stopwords, then score each line by how many question keywords
it matches. Word forms match by shared prefix, for example `return`/`returns` and
`internationally`/`international`. It returns up to three lines and nothing when nothing
matches, so the CEO question gets an empty context.

**Prompt:** use only the text under `Context:`, keep its exact numbers, and when the answer
isn't there reply exactly *"I don't know. Please contact our support team."*

**Sample:** `"What's your CEO's home address?"` → retriever returns `[]` → *"i don't know.
please contact our support team."* With an empty prompt and no context, the model said *"I
can't provide that information"*, which the check rejected. For "Do you offer student
discounts?" it said *"Yes, I offer student discounts."*

**What I learned:** Retrieval alone isn't grounding. With the right context but a plain
prompt, the model still invented a "loyalty program" and an answer about the Berlin store.
The strict prompt fixed both, but it went one step too far on *"Can I send back a final-sale
item?"*. The answer ("Final-sale items cannot be returned") was in the context, yet it said
"I don't know". Strict grounding trades hallucinations for some over-refusal. I did not tune
the prompt against this held-out case, so the number stays honest.

---

## What I learned overall

LLMs handle structured tasks well when the structure is spelled out. Each technique's
biggest effect was on the *shape* of the output: a single label, a final `DECISION:` line, a
JSON tool call, a fixed refusal. The model's knowledge was rarely the problem. They need
scaffolding wherever the right answer is *not acting*: not calling a tool, not answering
without evidence. There an 8B model follows instructions only partly, so the real guarantees
must come from code: parsing, argument validation, retrieval that returns nothing. I also
learned not to trust a passing check. Two of the four built-in checks passed for the wrong
reasons, and only held-out cases and an ablation showed what each prompt was actually doing.

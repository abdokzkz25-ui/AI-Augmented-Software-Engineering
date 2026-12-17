# Starter — LLM Gateway & Routing

Two LLM tasks (easy: sentiment, hard: bug explanation) routed through one `call_model` choke
point via **LiteLLM**, with task-aware routing and a per-route fallback. The defaults run
entirely on local **Ollama** models, so no API key is needed and the measured cost is $0.

## Setup
```bash
pip install -r requirements.txt
ollama serve                                   # in another terminal
ollama pull llama3.2:1b && ollama pull llama3.2:3b && ollama pull llama3.1:8b
python gateway_app.py                          # one request per task
python measure.py                              # 60 measured calls + 2 fallback demos (~5 min)
```

## Routing (defaults; override with environment variables)
| Task | Model (`*_MODEL`) | Fallback | Timeout | Max output |
|---|---|---|---|---|
| easy | `EASY_MODEL=ollama/llama3.2:3b` | `EASY_FALLBACK_MODEL=ollama/llama3.2:1b` | 30 s | 5 tokens |
| hard | `HARD_MODEL=ollama/llama3.1:8b` | `FALLBACK_MODEL=ollama/llama3.2:3b` | 120 s | 400 tokens |

Any LiteLLM model id works, for example `FALLBACK_MODEL=gpt-4.1-mini` with
`OPENAI_API_KEY` exported in your shell. Keys are read from the environment by LiteLLM and
are never stored in this folder.

## Files
- `gateway_app.py` — the gateway: `route()`, `call_model()` with fallback and loop guard,
  per-call latency, tokens, cost, and projected hosted cost
- `measure.py` — runs 10 inputs per task on every model size and prints the results table
- `results/calls.csv` — every measured call, with its output
- `results/manual_grades.csv` — my hand grades for the 30 bug explanations
- `results/run_log.txt` — the console log of the measured run
- `writeup.md` — results, recommended policy, and savings

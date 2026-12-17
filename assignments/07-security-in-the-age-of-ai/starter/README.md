# Starter — Vulnerable Bookstore

⚠️ **This app contains INTENTIONAL vulnerabilities** for the scan-and-fix exercise.
Do **not** deploy it or reuse this code in real projects. The planted issues are listed
in the header of `main.py` — that's your answer key.

## Setup
```bash
pip install -r requirements.txt
pytest                      # 26 tests; the LLM call is mocked
uvicorn main:app --reload   # http://localhost:8000  (docs at /docs)
```

## Scan
```bash
semgrep scan --config auto --config semgrep-rules.yml   # SAST + project secret/XSS rules
pip-audit -r requirements.txt                           # SCA (Semgrep's needs a login)
```
`semgrep-rules.yml` adds two rules for issues the community rules missed here: hardcoded
credentials and `innerHTML` assignments in the inline page script. Scan output from before
and after the fixes is in `reports/`.

## Configuration
Copy `.env.example` and export the values: `BOOKSTORE_API_KEY`, `BOOKSTORE_ADMIN_TOKEN`,
and `BOOKSTORE_CORS_ORIGINS` (comma-separated, default `http://localhost:8000`).

## Prompt-injection demo
With Ollama serving `llama3.1:8b` and the app on port 8017:
```bash
python injection_demo.py http://127.0.0.1:8017
```

## Endpoints
- `GET /books?q=...`, `GET /books/{id}`
- `POST /reviews` `{ "book_id": 1, "text": ... }`, `GET /reviews/{id}`
- `POST /summarize-review` `{ "text": ... }` — needs Ollama running (`llama3.1:8b`) for
  the prompt-injection exercise

## Files
- `main.py` — the vulnerable app (planted-issue list in the header)
- `static/index.html` — frontend with an XSS sink
- `test_main.py` — pytest suite (non-LLM paths)

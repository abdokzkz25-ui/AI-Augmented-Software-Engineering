# Link Shortener

A small FastAPI + SQLite service. `POST /shorten` stores a URL and returns a short code;
`GET /{code}` answers with a 307 redirect to that URL.

## Where things are

- `main.py` — the whole app: schema (`init_db`), code generation (`encode`), request
  model (`ShortenRequest`), and the routes.
- `test_main.py` — pytest suite. It calls the app through `TestClient`.
- `docs/TASKS.md` — the feature backlog. One task is one change.
- `links.db` — created on import next to `main.py`. Git-ignored; never commit it.

## Commands

```bash
pip install -r requirements.txt
pytest                       # run the suite
uvicorn main:app --reload    # http://localhost:8000, API docs at /docs
```

## Things that are easy to get wrong

- `GET /{code}` matches every single-segment path. Declare new single-segment GET routes
  above it, or they are never reached.
- `init_db` uses `CREATE TABLE IF NOT EXISTS`, so editing it does not change an existing
  `links.db`. A new column needs an upgrade step that also works on an old file.
- Generated codes come from the row id. Anything else that writes to `code` can collide
  with a code that has not been generated yet.
- `links.db` survives between test runs, so it already has rows when tests start.

## Product boundaries

- In scope: creating links, resolving them, and small facts about a link.
- Out of scope: user accounts, a UI, background workers, another database or an ORM.
- Keep it to one module and the packages in `requirements.txt`. Ask before adding either.
- Existing request and response fields are public. Add fields; do not rename or remove.

## Making a change

1. Understand: read the task, `main.py` and the related tests.
2. Test: write a test for the new behavior and watch it fail.
3. Implement: make the smallest change that passes.
4. Verify: run the full `pytest` suite and report the actual result.

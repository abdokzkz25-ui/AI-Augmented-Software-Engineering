# Starter — Habit Tracker

A tiny FastAPI + SQLite service for habits and daily check-ins. You'll add two features
on branches, open PRs, and run an AI reviewer.

## Setup
```bash
pip install -r requirements.txt -r requirements-dev.txt
make check                  # ruff + black --check + pytest; non-zero exit on any failure
uvicorn main:app --reload   # http://localhost:8000  (docs at /docs)
```

## Endpoints
- `POST /habits` `{ "name": ... }`
- `GET /habits`
- `POST /habits/{id}/checkin` `{ "day": "2026-09-22" }`
- `GET /habits/{id}/checkins`
- `GET /habits/{id}/streak` → `{ "habit_id": 1, "streak": 3 }`: consecutive days with a
  check-in, counting back from today (server date). A streak that ended yesterday still
  counts until today is over.

Invalid input gets a 422 with `detail[].msg`: a blank name (`name must not be empty`) or
a day that is not a real `YYYY-MM-DD` date.

## Files
- `main.py` — the app
- `test_main.py` — pytest suite
- `docs/TASKS.md` — the two features to implement

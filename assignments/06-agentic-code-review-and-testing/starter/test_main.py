from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

import main
from main import app

client = TestClient(app)


def test_create_and_list_habit():
    r = client.post("/habits", json={"name": "Read 20 minutes"})
    assert r.status_code == 200
    hid = r.json()["id"]
    r2 = client.get("/habits")
    assert r2.status_code == 200
    assert any(h["id"] == hid for h in r2.json())


def test_checkin_flow():
    hid = client.post("/habits", json={"name": "Stretch"}).json()["id"]
    r = client.post(f"/habits/{hid}/checkin", json={"day": "2026-09-22"})
    assert r.status_code == 200
    r2 = client.get(f"/habits/{hid}/checkins")
    assert r2.json() == ["2026-09-22"]


def test_checkin_unknown_habit_404():
    r = client.post("/habits/99999/checkin", json={"day": "2026-09-22"})
    assert r.status_code == 404


# A fixed "today" just after a year boundary keeps the streak tests deterministic.
TODAY = date(2026, 1, 2)


@pytest.mark.parametrize(
    "days_ago, expected",
    [
        ([], 0),
        ([0], 1),
        ([2, 0, 1], 3),  # out of order, crosses into the previous year
        ([1, 2, 3], 3),  # not done yet today: the run up to yesterday still counts
        ([2, 3], 0),  # nothing today or yesterday: the streak is broken
        ([0, 1, 3, 4], 2),  # gap ends the run
        ([0, 0, 1], 2),  # duplicate check-ins count once
        ([-1, 0], 1),  # future days are ignored
        ([-1], 0),  # only a future day
        ([0, 2], 1),  # gap at yesterday
    ],
)
def test_streak(monkeypatch, days_ago, expected):
    monkeypatch.setattr(main, "today", lambda: TODAY)
    hid = client.post("/habits", json={"name": "Walk"}).json()["id"]
    for n in days_ago:
        day = (TODAY - timedelta(days=n)).isoformat()
        assert client.post(f"/habits/{hid}/checkin", json={"day": day}).status_code == 200
    r = client.get(f"/habits/{hid}/streak")
    assert r.status_code == 200
    assert r.json() == {"habit_id": hid, "streak": expected}


def test_streak_unknown_habit_404():
    r = client.get("/habits/99999/streak")
    assert r.status_code == 404

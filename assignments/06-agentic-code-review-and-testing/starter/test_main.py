import pytest
from fastapi.testclient import TestClient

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


@pytest.mark.parametrize("name", ["", "   ", "\t\n", "\u200b", "\x00", "\ud800"])
def test_create_habit_rejects_blank_name(name):
    before = client.get("/habits").json()
    r = client.post("/habits", json={"name": name})
    assert r.status_code == 422
    assert "name must not be empty" in r.json()["detail"][0]["msg"]
    assert client.get("/habits").json() == before


def test_create_habit_trims_name():
    r = client.post("/habits", json={"name": "  Read  "})
    assert r.status_code == 200
    assert r.json()["name"] == "Read"
    assert {"id": r.json()["id"], "name": "Read"} in client.get("/habits").json()


@pytest.mark.parametrize(
    "day",
    [
        "",
        "tomorrow",
        "22-09-2026",
        "2026-9-22",
        "20260922",
        "2026-W39-2",
        "2026-09-22T10:00:00",
        " 2026-09-22",
        "2026-09-22\n",
        "2026-13-01",
        "2026-02-30",
        "\ud800",
    ],
)
def test_checkin_rejects_malformed_day(day):
    hid = client.post("/habits", json={"name": "Walk"}).json()["id"]
    r = client.post(f"/habits/{hid}/checkin", json={"day": day})
    assert r.status_code == 422
    assert "day must be a real date in YYYY-MM-DD format" in r.json()["detail"][0]["msg"]
    assert client.get(f"/habits/{hid}/checkins").json() == []


def test_checkin_accepts_leap_day():
    hid = client.post("/habits", json={"name": "Swim"}).json()["id"]
    r = client.post(f"/habits/{hid}/checkin", json={"day": "2028-02-29"})
    assert r.status_code == 200
    assert client.get(f"/habits/{hid}/checkins").json() == ["2028-02-29"]

import pytest
from fastapi.testclient import TestClient

import main
from main import app

client = TestClient(app)


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "test.db")
    main.init_db()


def test_search_books():
    r = client.get("/books", params={"q": "Python"})
    assert r.status_code == 200
    assert any("Python" in b["title"] for b in r.json())


def test_get_book():
    r = client.get("/books/1")
    assert r.status_code == 200
    assert "title" in r.json()


def test_add_and_list_reviews():
    client.post("/reviews", json={"book_id": 1, "text": "Great read"})
    r = client.get("/reviews/1")
    assert r.status_code == 200
    assert "Great read" in r.json()


def test_search_sql_injection_returns_nothing(temp_db):
    r = client.get("/books", params={"q": "' OR '1'='1"})
    assert r.status_code == 200
    assert r.json() == []


@pytest.mark.parametrize("char", ["%", "_", "\\"])
def test_search_matches_like_characters_literally(temp_db, char):
    assert client.get("/books", params={"q": char}).json() == []

    title = f"Odd {char} Title"
    with main.closing(main.get_db()) as conn:
        conn.execute("INSERT INTO books (title, author) VALUES (?, ?)", (title, "A"))
        conn.commit()

    r = client.get("/books", params={"q": char})
    assert [b["title"] for b in r.json()] == [title]


def test_cors_disallowed_origin_gets_no_allow_origin_header():
    origin = {"Origin": "https://evil.example"}
    r = client.get("/books", headers=origin)
    assert "access-control-allow-origin" not in r.headers

    preflight = client.options(
        "/reviews", headers={**origin, "Access-Control-Request-Method": "POST"}
    )
    assert "access-control-allow-origin" not in preflight.headers


def test_cors_allowed_origin_is_echoed():
    origin = main.CORS_ORIGINS[0]
    r = client.get("/books", headers={"Origin": origin})
    assert r.headers["access-control-allow-origin"] == origin

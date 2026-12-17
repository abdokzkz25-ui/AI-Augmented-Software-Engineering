import string
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def shorten(url="https://example.com", **body):
    return client.post("/shorten", json={"url": url, **body})


def location(code):
    r = client.get(f"/{code}", follow_redirects=False)
    assert r.status_code == 307
    return r.headers["location"]


def unique_alias():
    # links.db is kept between runs, so a fixed alias would be taken the second time.
    return uuid4().hex[:12]


def code_after(code):
    """The generated code that follows `code`: base62, a-z then A-Z then 0-9."""
    digits = string.ascii_letters + string.digits
    head, last = code[:-1], code[-1]
    if last != digits[-1]:
        return head + digits[digits.index(last) + 1]
    return (code_after(head) if head else digits[1]) + digits[0]


def test_shorten_and_redirect():
    r = client.post("/shorten", json={"url": "https://example.com"})
    assert r.status_code == 200
    code = r.json()["code"]
    assert code
    r2 = client.get(f"/{code}", follow_redirects=False)
    assert r2.status_code == 307
    assert r2.headers["location"] == "https://example.com"


def test_rejects_bad_url():
    r = client.post("/shorten", json={"url": "ftp://nope"})
    assert r.status_code == 400


def test_unknown_code_404():
    r = client.get("/does-not-exist", follow_redirects=False)
    assert r.status_code == 404


@pytest.mark.parametrize("prefix, length", [("", 12), ("A_-", 12), ("", 32)])
def test_custom_alias_becomes_the_code(prefix, length):
    alias = (prefix + uuid4().hex)[:length]
    r = shorten(alias=alias)
    assert r.status_code == 200
    assert r.json() == {"code": alias, "short_url": f"/{alias}"}
    assert location(alias) == "https://example.com"


def test_null_alias_generates_a_code():
    r = shorten(alias=None)
    assert r.status_code == 200
    assert location(r.json()["code"]) == "https://example.com"


def test_taken_custom_alias_409_and_keeps_original_url():
    alias = unique_alias()
    assert shorten(alias=alias).status_code == 200
    assert shorten("https://other.example", alias=alias).status_code == 409
    assert location(alias) == "https://example.com"


def test_generated_code_as_alias_409():
    code = shorten().json()["code"]
    assert shorten(alias=code).status_code == 409


@pytest.mark.parametrize("alias", ["", "a" * 33, "has space", "a/b", "a.b", "café", "abc\n"])
def test_invalid_alias_400(alias):
    assert shorten(alias=alias).status_code == 400


@pytest.mark.parametrize("alias", ["docs", "redoc"])
def test_reserved_alias_409(alias):
    assert shorten(alias=alias).status_code == 409


def test_generation_skips_codes_claimed_by_aliases():
    # Each alias request uses one row id, so these are the next two codes to be generated.
    third = code_after(code_after(code_after(shorten().json()["code"])))
    claimed = [third, code_after(third)]
    for alias in claimed:
        assert shorten(alias=alias).status_code == 200
    r = shorten("https://generated.example")
    assert r.status_code == 200
    code = r.json()["code"]
    assert code not in claimed
    assert location(code) == "https://generated.example"
    for alias in claimed:
        assert location(alias) == "https://example.com"

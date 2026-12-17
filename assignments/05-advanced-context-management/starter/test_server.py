"""Tests for the Data Explorer tools. No network: httpx.get is replaced in every test.

Run:  pip install pytest && pytest
"""

import httpx
import pytest

import server


def country(common, official, cca2, cca3, **fields):
    return {
        "name": {"common": common, "official": official},
        "cca2": cca2,
        "cca3": cca3,
        "capital": [],
        "region": "Test",
        "subregion": "Test",
        "altSpellings": [cca2],
        "currencies": {},
        "languages": {},
        "borders": [],
        **fields,
    }


DATASET = [
    country(
        "Germany",
        "Federal Republic of Germany",
        "DE",
        "DEU",
        capital=["Berlin"],
        altSpellings=["DE", "Bundesrepublik Deutschland"],
        currencies={"EUR": {"name": "Euro", "symbol": "€"}},
        languages={"deu": "German"},
        borders=["NER", "XXX"],
    ),
    country("Niger", "Republic of Niger", "NE", "NER"),
    country("Nigeria", "Federal Republic of Nigeria", "NG", "NGA"),
    country(
        "Türkiye",
        "Republic of Türkiye",
        "TR",
        "TUR",
        altSpellings=["Republic of Turkey"],
    ),
    country("Antarctica", "Antarctica", "AQ", "ATA"),
]


def respond_with(monkeypatch, status=200, **kwargs):
    calls = []

    def fake_get(url, **_):
        calls.append(url)
        return httpx.Response(status, request=httpx.Request("GET", url), **kwargs)

    monkeypatch.setattr(server.httpx, "get", fake_get)
    return calls


def fail_with(monkeypatch, exc):
    def fake_get(url, **_):
        raise exc

    monkeypatch.setattr(server.httpx, "get", fake_get)


@pytest.fixture(autouse=True)
def dataset(monkeypatch):
    monkeypatch.setattr(server, "_countries", None)
    return respond_with(monkeypatch, json=DATASET)


# --- get_country_details ------------------------------------------------------------
def test_details_shape():
    assert server.get_country_details("Germany") == {
        "name": "Germany",
        "currencies": [{"code": "EUR", "name": "Euro", "symbol": "€"}],
        "languages": ["German"],
        "borders": [{"code": "NER", "name": "Niger"}, {"code": "XXX", "name": None}],
        "flag_url": server.FLAG_URL.format(cca3="deu"),
    }


@pytest.mark.parametrize("name", ["germany", "  GERMANY ", "DE", "deu", "Deutschland"])
def test_details_accepts_other_spellings(name):
    assert server.get_country_details(name)["name"] == "Germany"


@pytest.mark.parametrize("name", ["Turkiye", "Türkiye", "Turkey"])
def test_details_ignores_accents_and_knows_old_names(name):
    assert server.get_country_details(name)["name"] == "Türkiye"


def test_exact_name_beats_partial_match():
    assert server.get_country_details("Niger")["name"] == "Niger"


def test_ambiguous_name_lists_candidates():
    result = server.get_country_details("federal republic")
    assert "matches 2 countries" in result["error"]
    assert result["candidates"] == ["Germany", "Nigeria"]


def test_missing_facts_are_empty_lists():
    result = server.get_country_details("Antarctica")
    assert result["currencies"] == result["languages"] == result["borders"] == []


def test_unknown_country():
    result = server.get_country_details("Atlantis")
    assert "no country found" in result["error"] and result["hint"]


# --- search_countries ---------------------------------------------------------------
def test_search_shape_and_limit():
    assert server.search_countries("germany") == [
        {"name": "Germany", "capital": "Berlin", "region": "Test", "subregion": "Test"}
    ]
    assert len(server.search_countries("niger", limit=1)) == 1


def test_search_without_match_is_empty():
    assert server.search_countries("Atlantis") == []


@pytest.mark.parametrize("limit", [0, -1, 26])
def test_search_rejects_bad_limit(limit):
    assert "limit must be" in server.search_countries("niger", limit=limit)[0]["error"]


# --- failures shared by both tools --------------------------------------------------
def both(text):
    return [server.search_countries(text)[0], server.get_country_details(text)]


@pytest.mark.parametrize("text", ["", "   ", "x" * 101])
def test_bad_text_is_rejected_without_a_request(dataset, text):
    assert all("must" in result["error"] for result in both(text))
    assert dataset == []


@pytest.mark.parametrize(
    "exc, expected",
    [
        (httpx.ReadTimeout("slow"), "did not respond within"),
        (httpx.ConnectError("down"), "could not reach"),
    ],
)
def test_network_failure_is_retryable(monkeypatch, exc, expected):
    fail_with(monkeypatch, exc)
    for result in both("Germany"):
        assert expected in result["error"] and result["retryable"] is True


@pytest.mark.parametrize(
    "response, expected, retryable",
    [
        ({"status": 503}, "HTTP 503", True),
        ({"status": 429}, "HTTP 429", True),
        ({"status": 404}, "HTTP 404", False),
        ({"text": "<html>"}, "not valid JSON", False),
        ({"json": {"message": "moved"}}, "unexpected format", False),
    ],
)
def test_bad_response(monkeypatch, response, expected, retryable):
    respond_with(monkeypatch, **response)
    for result in both("Germany"):
        assert expected in result["error"] and result["retryable"] is retryable
        assert ("Retrying will not help" in result["hint"]) is not retryable


def test_failure_is_not_cached(monkeypatch):
    fail_with(monkeypatch, httpx.ReadTimeout("slow"))
    assert "error" in server.get_country_details("Germany")
    respond_with(monkeypatch, json=DATASET)
    assert server.get_country_details("Germany")["name"] == "Germany"


def test_dataset_is_downloaded_once(dataset):
    server.get_country_details("Germany")
    server.search_countries("Niger")
    assert len(dataset) == 1

"""Data Explorer — MCP server for Week 5.

Wraps an open country dataset and exposes it to an agent as two read-only MCP tools
over STDIO: `search_countries` finds countries by name, `get_country_details` returns
currencies, languages, borders and the flag for one of them.

Data source: the open `mledoze/countries` dataset (the data REST Countries was built
on), served as one JSON file from GitHub. No API key. It is fetched over HTTPS on the
first call and cached in memory, so HTTP errors and timeouts are real failure modes.

Both tools report problems as data, `{"error": ..., "hint": ...}`, instead of raising,
so the model can read what went wrong and decide what to do next.

Setup:
    pip install -r requirements.txt
Run (STDIO) — register this command in your MCP client (see README.md):
    python server.py
"""

import os
import unicodedata

import httpx
from mcp.server.fastmcp import FastMCP

DATA_URL = os.environ.get(  # overridable, so a failing source can be tried on purpose
    "COUNTRIES_DATA_URL",
    "https://raw.githubusercontent.com/mledoze/countries/master/countries.json",
)
# Flag files are named with the LOWERCASE cca3 code: data/deu.svg exists, data/DEU.svg
# is a 404.
FLAG_URL = "https://raw.githubusercontent.com/mledoze/countries/master/data/{cca3}.svg"

TIMEOUT_SECONDS = 15
MAX_QUERY_LENGTH = 100
MAX_LIMIT = 25

mcp = FastMCP("data-explorer")

_countries: list[dict] | None = None  # in-memory cache of the dataset


class DatasetError(Exception):
    """The dataset could not be loaded. The message is safe to show to the model.

    `retryable` tells the model whether trying again can help: a timeout or a 5xx can
    clear up, a 404 or a malformed file will not.
    """

    def __init__(self, message: str, retryable: bool):
        super().__init__(message)
        self.retryable = retryable


def load_countries() -> list[dict]:
    """Download the dataset once and cache it. Raises DatasetError on any failure.

    A failure is not cached, so the next call tries again.
    """
    global _countries
    if _countries is None:
        try:
            resp = httpx.get(DATA_URL, timeout=TIMEOUT_SECONDS, follow_redirects=True)
            resp.raise_for_status()
            data = resp.json()
        except httpx.TimeoutException as exc:
            raise DatasetError(
                f"the country dataset did not respond within {TIMEOUT_SECONDS} seconds",
                retryable=True,
            ) from exc
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            raise DatasetError(
                f"the country dataset returned HTTP {status}",
                retryable=status >= 500 or status == 429,
            ) from exc
        except httpx.HTTPError as exc:
            raise DatasetError(
                f"could not reach the country dataset ({type(exc).__name__})",
                retryable=True,
            ) from exc
        except ValueError as exc:  # body was not JSON
            raise DatasetError(
                "the country dataset was not valid JSON", retryable=False
            ) from exc
        if not isinstance(data, list) or not data:
            raise DatasetError(
                "the country dataset had an unexpected format", retryable=False
            )
        _countries = data
    return _countries


def _error(message: str, hint: str, **extra) -> dict:
    return {"error": message, "hint": hint, **extra}


def _upstream_error(exc: DatasetError) -> dict:
    if exc.retryable:
        hint = "This may be temporary. Try once more; if it fails again, tell the user."
    else:
        hint = (
            "Retrying will not help, with this or any other name. Tell the user the "
            "country data is unavailable, and do not answer from memory instead."
        )
    return _error(str(exc), hint, retryable=exc.retryable)


def _fold(text: str) -> str:
    """Lowercase and strip accents, so "Turkiye" matches "Türkiye"."""
    decomposed = unicodedata.normalize("NFKD", text.strip())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).casefold()


def _check_text(value: str, field: str) -> dict | None:
    """Return an error for text that cannot be a country name, otherwise None."""
    if not value.strip():
        return _error(
            f"{field} must not be empty", "Pass a country name such as 'Germany'."
        )
    if len(value) > MAX_QUERY_LENGTH:
        return _error(
            f"{field} must be at most {MAX_QUERY_LENGTH} characters",
            "Pass only the country name, not a sentence.",
        )
    return None


def _names(country: dict) -> list[str]:
    return [country["name"]["common"], country["name"]["official"]]


def _find_by_name(name: str, countries: list[dict]) -> list[dict]:
    """Find the countries `name` could mean, trying the strictest match first.

    An exact hit must win over a partial one, or "Niger" would also mean Nigeria.
    """
    wanted = _fold(name)
    exact_name = [c for c in countries if wanted in map(_fold, _names(c))]
    if exact_name:
        return exact_name
    exact_other = [
        c
        for c in countries
        if wanted in map(_fold, [c["cca2"], c["cca3"], *c.get("altSpellings", [])])
    ]
    if exact_other:
        return exact_other
    return [
        c
        for c in countries
        if any(wanted in _fold(n) for n in [*_names(c), *c.get("altSpellings", [])])
    ]


@mcp.tool()
def search_countries(query: str, limit: int = 5) -> list[dict]:
    """Search countries by full or partial name.

    Use this to discover which countries match, or to get a capital or region. For
    currencies, languages, borders or a flag, use get_country_details.

    Args:
        query: Full or partial country name, e.g. "guinea". Case and accents are ignored.
        limit: Maximum number of results, from 1 to 25.

    Returns a list of {name, capital, region, subregion}. The list is empty when nothing
    matches. On a problem it holds one {error, hint} object.
    """
    problem = _check_text(query, "query")
    if problem:
        return [problem]
    if not 1 <= limit <= MAX_LIMIT:
        return [
            _error(
                f"limit must be between 1 and {MAX_LIMIT}", "Leave limit out to use 5."
            )
        ]
    try:
        countries = load_countries()
    except DatasetError as exc:
        return [_upstream_error(exc)]

    q = _fold(query)
    matches = [c for c in countries if any(q in _fold(n) for n in _names(c))]
    return [
        {
            "name": c["name"]["common"],
            "capital": (c.get("capital") or [None])[0],
            "region": c.get("region"),
            "subregion": c.get("subregion"),
        }
        for c in matches[:limit]
    ]


@mcp.tool()
def get_country_details(name: str) -> dict:
    """Get the currencies, languages, land borders and flag of ONE country.

    Args:
        name: Country name or ISO code, e.g. "Germany", "Deutschland", "DE" or "DEU".
            Case and accents are ignored.

    Returns {name, currencies: [{code, name, symbol}], languages: [str],
    borders: [{code, name}], flag_url}. Empty lists are real answers: an island has no
    land borders. On a problem it returns {error, hint}; when the name fits several
    countries, `candidates` lists them so you can call again with one.
    """
    problem = _check_text(name, "name")
    if problem:
        return problem
    try:
        countries = load_countries()
    except DatasetError as exc:
        return _upstream_error(exc)

    matches = _find_by_name(name, countries)
    if not matches:
        return _error(
            f"no country found for {name.strip()!r}",
            "Check the spelling, or use search_countries with part of the name.",
        )
    if len(matches) > 1:
        return _error(
            f"{name.strip()!r} matches {len(matches)} countries",
            "Call again with one name from candidates.",
            candidates=[c["name"]["common"] for c in matches[:10]],
        )

    country = matches[0]
    name_by_code = {c["cca3"]: c["name"]["common"] for c in countries}
    return {
        "name": country["name"]["common"],
        "currencies": [
            {"code": code, "name": cur.get("name"), "symbol": cur.get("symbol")}
            for code, cur in (country.get("currencies") or {}).items()
        ],
        "languages": list((country.get("languages") or {}).values()),
        "borders": [
            {"code": code, "name": name_by_code.get(code)}
            for code in country.get("borders") or []
        ],
        "flag_url": FLAG_URL.format(cca3=country["cca3"].lower()),
    }


if __name__ == "__main__":
    mcp.run()

# Data Explorer — MCP server

An MCP server over the open, no-key **[mledoze/countries](https://github.com/mledoze/countries)**
dataset (the data REST Countries was built on). It gives an agent two read-only tools:
`search_countries` and `get_country_details`. Transport is **STDIO** only.

The dataset is one JSON file fetched from GitHub on the first tool call and cached in memory
for the life of the server. A failed download is not cached, so the next call tries again.

## Install

Python 3.10 or newer.

```bash
pip install -r requirements.txt     # mcp<2 and httpx
pip install pytest                  # only to run the tests
```

## Run

```bash
python server.py
```

It speaks MCP over STDIO, so it prints nothing and waits for a client. Stop it with Ctrl+C.

```bash
pytest                              # 30 tests; no network needed, httpx is replaced
```

| Environment variable | Default | Use |
|---|---|---|
| `COUNTRIES_DATA_URL` | the mledoze `countries.json` on GitHub | point at a mirror, or at a bad URL to see the error handling |

## Register in an MCP client

**Claude Code.** `.mcp.json` in this folder registers the server for the project. Start
`claude` here and approve the server when asked, or register it yourself:

```bash
claude mcp add data-explorer -- python /absolute/path/to/server.py
claude mcp list                     # should show data-explorer as connected
```

**Claude Desktop** (`claude_desktop_config.json`), or any client using the same format:

```json
{
  "mcpServers": {
    "data-explorer": { "command": "python", "args": ["/absolute/path/to/server.py"] }
  }
}
```

Use the Python that has the requirements installed, for example the full path to a
virtualenv's `python`, because the client starts the process itself.

## Tool reference

Both tools report problems as data, not exceptions:
`{"error": "...", "hint": "what to do next"}`. An upstream failure also has `"retryable"`:
`true` for a timeout, a connection failure, HTTP 429 or a 5xx; `false` for any other HTTP
error or a malformed file.

### `search_countries(query, limit=5)`

Finds countries whose common or official name contains `query`. Case and accents are ignored.

| Parameter | Type | Rules |
|---|---|---|
| `query` | string | required; 1–100 characters after trimming |
| `limit` | integer | 1–25, default 5 |

Returns a list of `{name, capital, region, subregion}`. No match is an empty list, not an
error. An error is a one-item list.

```text
search_countries("guinea", limit=2)
-> [{"name": "Guinea", "capital": "Conakry", "region": "Africa", "subregion": "Western Africa"},
    {"name": "Guinea-Bissau", "capital": "Bissau", "region": "Africa", "subregion": "Western Africa"}]

search_countries("land", limit=0)
-> [{"error": "limit must be between 1 and 25", "hint": "Leave limit out to use 5."}]
```

### `get_country_details(name)`

Currencies, languages, land borders and flag of **one** country.

| Parameter | Type | Rules |
|---|---|---|
| `name` | string | required; 1–100 characters. A common or official name, another spelling from the dataset (`Deutschland`, `Turkey`), or an ISO code (`DE`, `DEU`). Case and accents are ignored. |

Name matching runs from strictest to loosest. An exact common or official name wins
(`Niger` is Niger, not Nigeria). Next come codes and other spellings, then partial
names. If the name still fits several countries, the result is an error with
`candidates`.

```text
get_country_details("Libya")
-> {"name": "Libya",
    "currencies": [{"code": "LYD", "name": "Libyan dinar", "symbol": "د.ل"}],
    "languages": ["Arabic"],
    "borders": [{"code": "DZA", "name": "Algeria"}, {"code": "TCD", "name": "Chad"},
                {"code": "EGY", "name": "Egypt"}, {"code": "NER", "name": "Niger"},
                {"code": "SDN", "name": "Sudan"}, {"code": "TUN", "name": "Tunisia"}],
    "flag_url": "https://raw.githubusercontent.com/mledoze/countries/master/data/lby.svg"}

get_country_details("korea")
-> {"error": "'korea' matches 2 countries",
    "hint": "Call again with one name from candidates.",
    "candidates": ["South Korea", "North Korea"]}

get_country_details("Atlantis")
-> {"error": "no country found for 'Atlantis'",
    "hint": "Check the spelling, or use search_countries with part of the name."}
```

Empty lists are real answers: Iceland has no land borders, and Antarctica has no currency or
language in the dataset.

### Errors at a glance

| Situation | Result |
|---|---|
| empty or blank text, or longer than 100 characters | `error`, no request made |
| `limit` outside 1–25 | `error`, no request made |
| no country matches (`get_country_details`) | `error` with a hint to use `search_countries` |
| name fits several countries | `error` with up to 10 `candidates` |
| timeout (15 s), connection failure, HTTP 429 / 5xx | `error`, `retryable: true` |
| other HTTP error, body not JSON, not a list | `error`, `retryable: false`, hint says not to answer from memory |

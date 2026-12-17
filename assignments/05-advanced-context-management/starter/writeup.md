# Week 5 writeup: Data Explorer MCP server

**Client:** Claude Code CLI 2.1.352 (Sonnet 5.5) · **Transport:** STDIO · **Tests:** `pytest`,
30 passed, offline.

## 1. Transcript: an agent calling both tools

Full transcript, with every call and raw result: [`transcript.md`](transcript.md). I ran Claude
Code non-interactively, with the server in an MCP config file and the built-in tools turned off
(`--tools ""`), so the two MCP tools were the only way the model could get data. The session
started with `data-explorer` reported as `connected`. Shortened excerpt from run 1:

```text
search_countries(query='guinea', limit=25)
-> {"result": [{"name": "Guinea", "capital": "Conakry", ...}, {"name": "Guinea-Bissau", ...},
               {"name": "Equatorial Guinea", ...}, {"name": "Papua New Guinea", ...}]}

get_country_details(name='Libya')
-> {"name": "Libya", "currencies": [{"code": "LYD", "name": "Libyan dinar", "symbol": "د.ل"}],
    "languages": ["Arabic"], "borders": [{"code": "DZA", "name": "Algeria"}, ... 6 in total],
    "flag_url": "https://raw.githubusercontent.com/mledoze/countries/master/data/lby.svg"}

get_country_details(name='Niger')   -> {"name": "Niger", ...}      (not Nigeria)
get_country_details(name='Turkey')  -> {"name": "Türkiye", ...}    (older name found in altSpellings)
get_country_details(name='')        -> {"error": "name must not be empty", "hint": "..."}
get_country_details(name='Atlantis')-> {"error": "no country found for 'Atlantis'", "hint": "..."}
search_countries(query='land', limit=0)
-> {"result": [{"error": "limit must be between 1 and 25", "hint": "Leave limit out to use 5."}]}
```

The model turned these into a table of capitals and a Libya summary, and reported each error
case without stopping.

## 2. How I handled errors

- **Bad input never reaches the network.** Blank text, text over 100 characters, and a
  `limit` outside 1–25 return an `error` straight away. The starter's `matches[:limit]`
  turned `limit=-1` into "everything but the last match" without complaint.
- **Every failure becomes data, never a crash.** `load_countries` turns timeouts, connection
  failures, HTTP status errors, a non-JSON body and a body that isn't a list into one
  `DatasetError` with a readable message. A failure is not cached, so the next call tries
  again.
- **No match is not the same as an error.** An empty search returns `[]`. Antarctica's empty
  currency list is a real answer. An unknown country and an ambiguous one are errors with a
  `hint`, and the ambiguous case includes `candidates` so the model can call again.
- **Tests without the network.** `test_server.py` replaces `httpx.get` to simulate a timeout,
  a connection error, 404, 429 and 503, an HTML body and a wrong shape. It also checks
  that a failure is not cached and that the dataset is downloaded only once (30 tests).

Two problems only showed up by using the data and the client:

1. **The starter's flag URL hint gives broken links.** `FLAG_URL.format(cca3=c["cca3"])` with
   `DEU` returns 404 on GitHub; the file is `deu.svg`. I lowercase the code.
2. **My first error hint made the agent behave badly.** I pointed the server at a missing file
   (run 2). The hint said *"This is a temporary upstream problem. Try again later."*, so the
   agent retried with `JP`, got the same 404, and then answered from its own memory ("Japanese
   yen"). A 404 is not temporary. Now each upstream error carries `retryable`, true only for
   timeouts, connection errors, 429 and 5xx. A permanent failure's hint says retrying will not
   help and not to answer from memory. In run 3, with the same failure, the agent made **one**
   call instead of two and reported that the data was unavailable.

## 3. What I learned

An MCP server decides what context an agent can reach, and also how the agent reads the
gaps. The tool description, the shape of the result and the wording of an error are all
instructions to the model. Run 2 showed that a single misleading hint was enough to get a retry
and an answer from memory. Returning small, specific fields (names instead of raw `cca3`
codes, a ready flag URL, `candidates`) means the model does less guessing between calls.
Validating input and returning errors as data keeps the control on the server side,
where the rules can be tested, instead of hoping the model will be careful.

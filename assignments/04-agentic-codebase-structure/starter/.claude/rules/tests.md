---
paths:
  - "test_*.py"
  - "tests/**/*.py"
---

# Writing tests in this repository

- Go through the HTTP API with `TestClient`. Do not call `encode`, `get_db` or run SQL
  from a test, unless the test is about a database upgrade, which the API cannot show.
- Cover success and failure: each new behavior gets at least one test for the accepted
  case and one for the rejected or missing case.
- Assert what a caller can see: status code, JSON body, `location` header.
- Each test creates the data it needs and passes when run alone or in any order.
- `links.db` is kept between runs. Use a unique value (for example from `uuid4`) wherever
  a fixed one would already exist the second time the suite runs.
- Pass `follow_redirects=False` when checking a redirect. Otherwise the client follows it.

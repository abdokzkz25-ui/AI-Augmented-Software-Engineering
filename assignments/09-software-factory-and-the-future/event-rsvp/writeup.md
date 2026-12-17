# Week 9 writeup: generate, then critique

## How the app was generated, and the deviation

**Bolt.new was not used.** It needs an interactive browser session with my account's credits,
and this work was done from the terminal. Instead, `starter/PROMPT.md` was given **verbatim** to a
fresh Claude Code session (Sonnet 5.5), started in an empty folder with nothing but the prompt.
It had permission to write files, run npm and node, and run its own smoke tests. That makes it
an AI app generator in the same sense, but the platform is different, so the results say nothing
about Bolt specifically. To compare, paste the same prompt into bolt.new.

| | |
|---|---|
| Prompt | the `PROMPT.md` text from "Build a small **Event RSVP** web app" to the end, unchanged |
| Iterations | **1**. The first result met the whole scope, so no follow-up prompt was needed |
| Generator run | 20 turns, about 2 minutes |
| Stack it chose | Node 22 + Express 5, server-rendered HTML, built-in `node:sqlite`, `node:test` |
| Result | commit `93f693b`, exported unedited; 511 lines of JavaScript; 6 tests, all passing |

**Scope check of v1:** event CRUD ✓ · RSVP yes/no with name and email ✓ · capacity enforced,
"Event full" shown ✓ · live yes/capacity count (polls `/api/events` every 3 s) ✓ · validation
with friendly messages ✓ · persistent SQLite file ✓ · simple UI ✓ · local-run instructions ✓.

It was better than I expected. It parameterizes every SQL query, escapes all HTML, takes the
write lock *before* checking capacity (a test fires 12 simultaneous RSVPs at 3 seats), blocks
cross-site form posts, and stops an edit from lowering capacity below current attendance.

## Issues found and fixed

Both fixes are in commit `e5f208c`. I fixed them directly in the code, **not by re-prompting
the generator**. Tests: 6 → 9, all passing.

### 1. Anyone could cancel anyone's seat (security)

RSVPs are keyed by email alone, and "submitting again changes the earlier answer". I ran this
against the live app:

```text
create event, capacity 1                 303
alice@example.com  yes                   303
bob@example.com    yes                   409  Event full
Bob submits "no" with alice@example.com  303  ← accepted; also renames her to "Bob"
bob@example.com    yes                   303  ← Bob now holds Alice's seat
```

The generator *knew*. Its README says, under Limitations, "anyone who knows an attendee's email
can change that RSVP". But it shipped the behavior anyway. Email addresses are not secrets, so
for an event with limited seats this is a real hole, not a footnote.

**Fix:** the first RSVP from a browser sets a random 256-bit token in an HttpOnly, SameSite=Lax
cookie. The RSVP stores its SHA-256 hash. A later submission for that email must come with the
same token, or it gets 409 "This email has already replied from another browser." An older
database gets the new column on startup. After the fix, the same sequence gives 409 for Bob's
attempt, and Alice keeps her seat. **Trade-off:** someone who clears their cookies can't change
their RSVP without accounts. That is documented in the README.

### 2. Events in the past behaved like upcoming ones (missing validation and UX)

```text
create event on 2020-01-01               303  ← accepted
RSVP yes to it                           303  ← accepted, a seat "taken" at a past event
home page                                ← the 2020 event is listed FIRST (sorted by date)
```

**Fix:**
- New events must start in the future. An existing event can still be edited after it has
  happened, but not moved into the past.
- At the start time, RSVPs close: 409, and the form is replaced by "RSVPs are closed".
- The home page lists upcoming events, then a **Past events** section with the most recent first.

Times are venue-local strings, so the server compares them with its own clock and must run in
the venue's time zone (`TZ`, now in the README). The clock is injectable: the generated tests
used a fixed date in January 2027, so without that they would have started failing on their
own a month from now.

### Not fixed
- **No accounts:** anyone can edit or delete any event. The prompt didn't ask for users, and
  the README says so.
- The cross-site check relies on the `Sec-Fetch-Site` header. Old browsers that don't send it
  aren't protected.

## What I learned

Generating the app took two minutes and one prompt; building the same thing by hand would have
taken me an afternoon. The generated code was also cleaner than a rushed version of mine would
have been. But both real problems were in what the prompt *didn't say*: who may change an RSVP,
and what happens once an event is over. The generator handled everything it was told. On
everything else it either made an assumption silently, or wrote the problem into a Limitations
section and moved on. So the engineer's job moves to the edges: reading the code adversarially,
running the attack, and deciding which "documented limitation" is actually a bug.

If this app had to **improve itself** with little human input, the first thing to break would be
its tests. They are written by the same model, so they share its blind spots. Here they encoded
"anyone can resubmit an email" as *correct* behavior, and pinned a date that would expire on its
own. A self-improving loop would happily keep that green. The guardrail I'd add is a set of
**invariants the generator cannot edit**, owned by a human: "an RSVP can only be changed by the
person who made it", "no RSVPs after the start", "never more yes RSVPs than capacity". Each one
becomes a test outside the generator's write permissions, and any change that breaks one goes to
a human instead of merging.

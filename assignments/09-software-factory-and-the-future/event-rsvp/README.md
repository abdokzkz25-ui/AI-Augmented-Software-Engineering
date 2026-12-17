# Event RSVP

Create events and collect yes/no RSVPs, with a capacity limit.

## Prerequisites

- Node.js 22.13 or newer (it uses the built-in `node:sqlite`) and npm.
- No database server and no API keys: data is stored in a local SQLite file.

## Install and run

```bash
npm install
npm start
```

Open <http://127.0.0.1:3000> and click **Create event**.

Node may print an `ExperimentalWarning` about SQLite. It is harmless.

## Environment

| Variable  | Default        | Purpose              |
|-----------|----------------|----------------------|
| `PORT`    | `3000`         | Port to listen on    |
| `HOST`    | `127.0.0.1`    | Address to listen on |
| `DB_FILE` | `data/rsvp.db` | SQLite database file |
| `TZ`      | the system's   | Time zone of the venue. Event times are entered as venue-local times and compared with the server's clock in this zone, for example `TZ=Europe/Istanbul npm start`. |

Data persists across restarts. To reset, stop the server and delete `data/`.

```bash
npm test      # run the tests (in-memory database)
npm run dev   # restart on file changes
```

## How RSVPs behave

- There is one RSVP per email address per event. Submitting again changes the earlier
  answer, but only from the browser that sent it. The browser gets a random token in an
  HttpOnly cookie, and the RSVP stores a hash of it. Anyone else who submits that email gets
  "This email has already replied from another browser".
- Events must be created with a date in the future. Once an event starts, RSVPs close and the
  event moves to **Past events** on the home page. It can still be edited, but not moved into
  the past.
- Once an event is full, new `yes` answers are refused. `no` answers are still accepted.
- Capacity cannot be edited below the number already attending.
- Attendee counts refresh every 3 seconds.
- Event times are shown exactly as entered (local time at the venue).

## Limitations

There are no user accounts. Anyone who can reach the app can create, edit, or delete
events. Add authentication before exposing it to the public internet.

An attendee who clears their cookies, or switches device, can't change their RSVP any more.
That is the price of stopping strangers from changing it without accounts. RSVPs saved before
the token existed can't be changed through the form either.

## Layout

```
src/server.js    startup
src/app.js       routes
src/db.js        SQLite storage and the capacity rule
src/validate.js  input validation
src/views.js     HTML templates
public/          styles and browser script
test/            end-to-end HTTP tests
```

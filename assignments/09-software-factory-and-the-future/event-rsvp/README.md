# Event RSVP

Create events and collect yes/no RSVPs, with a capacity limit.

## Run it

Requires Node.js 22.13 or newer.

```bash
npm install
npm start
```

Open <http://127.0.0.1:3000> and click **Create event**.

Node may print an `ExperimentalWarning` about SQLite. It is harmless.

| Variable  | Default        | Purpose              |
|-----------|----------------|----------------------|
| `PORT`    | `3000`         | Port to listen on    |
| `HOST`    | `127.0.0.1`    | Address to listen on |
| `DB_FILE` | `data/rsvp.db` | SQLite database file |

Data persists across restarts. To reset, stop the server and delete `data/`.

```bash
npm test      # run the tests (in-memory database)
npm run dev   # restart on file changes
```

## How RSVPs behave

- There is one RSVP per email address per event. Submitting again changes the earlier answer.
- Once an event is full, new `yes` answers are refused. `no` answers are still accepted.
- Capacity cannot be edited below the number already attending.
- Attendee counts refresh every 3 seconds.
- Event times are shown exactly as entered (local time at the venue).

## Limitations

There are no user accounts. Anyone who can reach the app can create, edit, or delete
events, and anyone who knows an attendee's email can change that RSVP. Add
authentication before exposing it to the public internet.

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

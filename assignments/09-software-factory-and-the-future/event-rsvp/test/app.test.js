import { test, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { createApp } from '../src/app.js';
import { openStore } from '../src/db.js';

let store, server, base, now, jars;
const NOW = new Date(2026, 11, 1, 12, 0); // local time, like event times

beforeEach(async () => {
  now = NOW;
  jars = new Map();
  store = openStore(':memory:');
  server = createApp(store, { now: () => now }).listen(0, '127.0.0.1');
  await new Promise((resolve) => server.once('listening', resolve));
  base = `http://127.0.0.1:${server.address().port}`;
});

afterEach(() => {
  server.closeAllConnections();
  server.close();
  store.close();
});

const EVENT = { title: 'Launch', description: 'Party', starts_at: '2027-01-15T18:00', location: 'Hall', capacity: '1' };

const post = (path, body, headers = {}) =>
  fetch(base + path, { method: 'POST', body: new URLSearchParams(body), headers, redirect: 'manual' });

// Each attendee keeps their own cookies, as if using their own browser; `jar` overrides that.
async function rsvp(email, status = 'yes', jar = email.toLowerCase()) {
  const headers = jars.has(jar) ? { cookie: jars.get(jar) } : {};
  const res = await post('/events/1/rsvps', { name: 'Sam', email, status }, headers);
  const cookie = res.headers.get('set-cookie');
  if (cookie) jars.set(jar, cookie.split(';')[0]);
  return res;
}

test('create, view, edit and delete an event', async () => {
  const created = await post('/events', EVENT);
  assert.equal(created.status, 303);
  assert.match(created.headers.get('location'), /^\/events\/1\?/);
  assert.match(await (await fetch(`${base}/events/1`)).text(), /Launch/);
  assert.match(await (await fetch(`${base}/`)).text(), /Launch/);

  assert.equal((await post('/events/1', { ...EVENT, title: 'Renamed' })).status, 303);
  assert.equal(store.getEvent(1).title, 'Renamed');

  await rsvp('a@example.com');
  assert.equal((await post('/events/1/delete', {})).status, 303);
  assert.equal((await fetch(`${base}/events/1`)).status, 404);
  assert.deepEqual(store.listAttendees(1), []);
});

test('rejects invalid events and RSVPs with messages', async () => {
  const bad = await post('/events', { ...EVENT, title: ' ', starts_at: '2027-02-31T10:00', capacity: '1.5' });
  assert.equal(bad.status, 422);
  const html = await bad.text();
  for (const message of [/Title is required/, /valid date/, /whole number/]) assert.match(html, message);
  assert.equal(store.listEvents().length, 0);

  await post('/events', EVENT);
  const badRsvp = await rsvp('nope', 'maybe');
  assert.equal(badRsvp.status, 422);
  const rsvpHtml = await badRsvp.text();
  assert.match(rsvpHtml, /valid email/);
  assert.match(rsvpHtml, /Choose yes or no/);
});

test('enforces capacity', async () => {
  await post('/events', EVENT);
  assert.equal((await rsvp('a@example.com')).status, 303);

  const full = await rsvp('b@example.com');
  assert.equal(full.status, 409);
  assert.match(await full.text(), /Event full/);

  assert.equal((await rsvp('b@example.com', 'no')).status, 303);
  assert.equal((await rsvp('b@example.com')).status, 409, 'switching no to yes is blocked');
  assert.equal((await rsvp('A@example.com')).status, 303, 'an attendee can resubmit');
  assert.equal(store.getEvent(1).yes_count, 1);

  await rsvp('a@example.com', 'no');
  assert.equal((await rsvp('b@example.com')).status, 303, 'a freed seat can be taken');
  assert.deepEqual(await (await fetch(`${base}/api/events`)).json(), [{ id: 1, capacity: 1, yes: 1 }]);
});

test('simultaneous RSVPs cannot overbook', async () => {
  await post('/events', { ...EVENT, capacity: '3' });
  const results = await Promise.all(Array.from({ length: 12 }, (_, i) => rsvp(`p${i}@example.com`)));
  assert.equal(results.filter((r) => r.status === 303).length, 3);
  assert.equal(store.getEvent(1).yes_count, 3);
});

test('capacity cannot drop below current attendance', async () => {
  await post('/events', { ...EVENT, capacity: '2' });
  await rsvp('a@example.com');
  await rsvp('b@example.com');
  assert.equal((await post('/events/1', EVENT)).status, 422);
  assert.equal(store.getEvent(1).capacity, 2);
});

test('escapes user input and blocks cross-site posts', async () => {
  await post('/events', { ...EVENT, title: '<script>x</script>' });
  const html = await (await fetch(`${base}/events/1`)).text();
  assert.ok(!html.includes('<script>x'));
  assert.equal((await post('/events/1/delete', {}, { 'sec-fetch-site': 'cross-site' })).status, 403);
  assert.ok(store.getEvent(1));
});

test('only the browser that sent an RSVP can change it', async () => {
  await post('/events', EVENT);
  assert.equal((await rsvp('alice@example.com')).status, 303);

  const hijack = await rsvp('alice@example.com', 'no', 'someone else');
  assert.equal(hijack.status, 409);
  assert.match(await hijack.text(), /another browser/);
  assert.equal(store.getEvent(1).yes_count, 1, 'the seat was not released');

  assert.equal((await rsvp('alice@example.com', 'no')).status, 303, 'alice can still change hers');
  assert.equal(store.getEvent(1).yes_count, 0);
});

test('past events: none created, RSVPs closed, listed after upcoming ones', async () => {
  const past = await post('/events', { ...EVENT, starts_at: '2026-11-30T18:00' });
  assert.equal(past.status, 422);
  assert.match(await past.text(), /in the future/);

  await post('/events', { ...EVENT, title: 'Soon', starts_at: '2026-12-01T13:00' });
  await post('/events', { ...EVENT, title: 'Later' });
  now = new Date(2026, 11, 1, 14, 0); // "Soon" has started

  const late = await rsvp('a@example.com');
  assert.equal(late.status, 409);
  assert.match(await late.text(), /already started/);
  assert.equal(store.getEvent(1).yes_count, 0);
  const page = await (await fetch(`${base}/events/1`)).text();
  assert.match(page, /RSVPs are closed/);
  assert.ok(!page.includes('Send RSVP'));

  const list = await (await fetch(`${base}/`)).text();
  const [later, heading, soon] = ['Later', 'Past events', 'Soon'].map((t) => list.indexOf(t));
  assert.ok(later < heading && heading < soon, 'upcoming first, then past');

  const edit = { ...EVENT, title: 'Soon, with notes', starts_at: '2026-12-01T13:00' };
  assert.equal((await post('/events/1', edit)).status, 303, 'an ended event can still be edited');
  const moved = await post('/events/2', { ...EVENT, starts_at: '2026-11-01T10:00' });
  assert.equal(moved.status, 422, 'but not moved into the past');
});

test('an existing database gets the token column', async () => {
  const { DatabaseSync } = await import('node:sqlite');
  const { mkdtempSync } = await import('node:fs');
  const { tmpdir } = await import('node:os');
  const file = `${mkdtempSync(`${tmpdir()}/rsvp-`)}/old.db`;
  const old = new DatabaseSync(file);
  old.exec(`CREATE TABLE rsvps (id INTEGER PRIMARY KEY, event_id INTEGER, name TEXT, email TEXT,
    status TEXT, UNIQUE (event_id, email))`);
  old.close();
  const upgraded = openStore(file);
  upgraded.close();
  const columns = new DatabaseSync(file).prepare('PRAGMA table_info(rsvps)').all().map((c) => c.name);
  assert.ok(columns.includes('token_hash'));
});

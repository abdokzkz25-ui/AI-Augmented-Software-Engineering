import { test, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { createApp } from '../src/app.js';
import { openStore } from '../src/db.js';

let store, server, base;

beforeEach(async () => {
  store = openStore(':memory:');
  server = createApp(store).listen(0, '127.0.0.1');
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

const rsvp = (email, status = 'yes') => post('/events/1/rsvps', { name: 'Sam', email, status });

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

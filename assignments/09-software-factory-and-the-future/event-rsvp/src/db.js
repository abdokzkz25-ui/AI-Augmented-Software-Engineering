import { DatabaseSync } from 'node:sqlite';
import { mkdirSync } from 'node:fs';
import { dirname } from 'node:path';

export class EventFullError extends Error {}
// The email already has an RSVP that was sent from another browser.
export class RsvpLockedError extends Error {}

export function openStore(file) {
  if (file !== ':memory:') mkdirSync(dirname(file), { recursive: true });
  const db = new DatabaseSync(file);
  db.exec(`
    PRAGMA foreign_keys = ON;
    PRAGMA busy_timeout = 5000;
    CREATE TABLE IF NOT EXISTS events (
      id          INTEGER PRIMARY KEY AUTOINCREMENT,
      title       TEXT NOT NULL,
      description TEXT NOT NULL,
      starts_at   TEXT NOT NULL,
      location    TEXT NOT NULL,
      capacity    INTEGER NOT NULL CHECK (capacity > 0)
    );
    CREATE TABLE IF NOT EXISTS rsvps (
      id       INTEGER PRIMARY KEY AUTOINCREMENT,
      event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
      name     TEXT NOT NULL,
      email    TEXT NOT NULL,
      status   TEXT NOT NULL CHECK (status IN ('yes', 'no')),
      token_hash TEXT,
      UNIQUE (event_id, email)
    );
  `);
  // Databases created before RSVP tokens existed: add the column. Their old RSVPs have no
  // token, so they can no longer be changed through the form.
  const columns = db.prepare('PRAGMA table_info(rsvps)').all().map((c) => c.name);
  if (!columns.includes('token_hash')) db.exec('ALTER TABLE rsvps ADD COLUMN token_hash TEXT');

  const withCount = `
    SELECT e.*, (SELECT COUNT(*) FROM rsvps r WHERE r.event_id = e.id AND r.status = 'yes') AS yes_count
    FROM events e`;

  const getEvent = (id) => db.prepare(`${withCount} WHERE e.id = ?`).get(id);

  // Takes the write lock up front, so a capacity check cannot go stale before the write.
  function transaction(fn) {
    db.exec('BEGIN IMMEDIATE');
    try {
      const result = fn();
      db.exec('COMMIT');
      return result;
    } catch (err) {
      db.exec('ROLLBACK');
      throw err;
    }
  }

  return {
    getEvent,
    listEvents: () => db.prepare(`${withCount} ORDER BY e.starts_at, e.id`).all(),
    listAttendees: (eventId) =>
      db.prepare(`SELECT name FROM rsvps WHERE event_id = ? AND status = 'yes' ORDER BY id`).all(eventId),

    createEvent: (e) =>
      Number(
        db
          .prepare('INSERT INTO events (title, description, starts_at, location, capacity) VALUES (?, ?, ?, ?, ?)')
          .run(e.title, e.description, e.starts_at, e.location, e.capacity).lastInsertRowid,
      ),

    // Returns false when the new capacity would be below the number already attending.
    updateEvent: (id, e) =>
      transaction(() => {
        if (e.capacity < getEvent(id).yes_count) return false;
        db.prepare('UPDATE events SET title = ?, description = ?, starts_at = ?, location = ?, capacity = ? WHERE id = ?')
          .run(e.title, e.description, e.starts_at, e.location, e.capacity, id);
        return true;
      }),

    deleteEvent: (id) => db.prepare('DELETE FROM events WHERE id = ?').run(id),

    // One RSVP per email per event. Only the browser that sent it (same token) may change it,
    // so knowing someone's email is not enough to cancel their seat.
    saveRsvp: (eventId, { name, email, status }, tokenHash) =>
      transaction(() => {
        const previous = db
          .prepare('SELECT status, token_hash FROM rsvps WHERE event_id = ? AND email = ?')
          .get(eventId, email);
        if (previous && previous.token_hash !== tokenHash) throw new RsvpLockedError();
        const takesSeat = status === 'yes' && previous?.status !== 'yes';
        const event = getEvent(eventId);
        if (takesSeat && event.yes_count >= event.capacity) throw new EventFullError();
        db.prepare(`
          INSERT INTO rsvps (event_id, name, email, status, token_hash) VALUES (?, ?, ?, ?, ?)
          ON CONFLICT (event_id, email) DO UPDATE SET name = excluded.name, status = excluded.status
        `).run(eventId, name, email, status, tokenHash);
        return previous ? 'updated' : 'created';
      }),

    close: () => db.close(),
  };
}

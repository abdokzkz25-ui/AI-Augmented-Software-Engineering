import { DatabaseSync } from 'node:sqlite';
import { mkdirSync } from 'node:fs';
import { dirname } from 'node:path';

export class EventFullError extends Error {}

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
      UNIQUE (event_id, email)
    );
  `);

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

    // One RSVP per email per event: submitting again changes the earlier answer.
    saveRsvp: (eventId, { name, email, status }) =>
      transaction(() => {
        const previous = db.prepare('SELECT status FROM rsvps WHERE event_id = ? AND email = ?').get(eventId, email);
        const takesSeat = status === 'yes' && previous?.status !== 'yes';
        const event = getEvent(eventId);
        if (takesSeat && event.yes_count >= event.capacity) throw new EventFullError();
        db.prepare(`
          INSERT INTO rsvps (event_id, name, email, status) VALUES (?, ?, ?, ?)
          ON CONFLICT (event_id, email) DO UPDATE SET name = excluded.name, status = excluded.status
        `).run(eventId, name, email, status);
        return previous ? 'updated' : 'created';
      }),

    close: () => db.close(),
  };
}

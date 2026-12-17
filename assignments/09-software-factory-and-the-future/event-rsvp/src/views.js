import { LIMITS } from './validate.js';

const ENTITIES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ENTITIES[c]);

// Event times are wall-clock times at the venue, so format them without any zone shift.
const formatDate = (value) =>
  new Intl.DateTimeFormat('en-GB', { dateStyle: 'full', timeStyle: 'short', timeZone: 'UTC' }).format(
    new Date(`${value}Z`),
  );

const layout = (title, body) => `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>${esc(title)} · Event RSVP</title>
  <link rel="stylesheet" href="/style.css">
  <script src="/app.js" defer></script>
</head>
<body>
  <header><a class="brand" href="/">Event RSVP</a><a class="button" href="/events/new">Create event</a></header>
  <main>${body}</main>
</body>
</html>`;

const count = (event) => {
  const full = event.yes_count >= event.capacity;
  return `<p class="count" data-event-id="${event.id}">
    <span><strong data-yes>${event.yes_count}</strong> / <span data-capacity>${event.capacity}</span> attending</span>
    <span class="badge" data-full ${full ? '' : 'hidden'}>Event full</span>
  </p>`;
};

const banner = (kind, message) =>
  message ? `<p class="banner ${kind}" role="${kind === 'error' ? 'alert' : 'status'}">${esc(message)}</p>` : '';

const fieldError = (errors, key) => (errors[key] ? `<small class="error" id="${key}-error">${esc(errors[key])}</small>` : '');

const invalid = (errors, key) => (errors[key] ? `aria-invalid="true" aria-describedby="${key}-error"` : '');

function input(label, key, values, errors, attrs = '') {
  return `<label>${label}
    <input name="${key}" value="${esc(values[key])}" required ${attrs} ${invalid(errors, key)}>
    ${fieldError(errors, key)}
  </label>`;
}

const cards = (events) =>
  events
    .map(
      (e) => `<li class="card">
        <h2><a href="/events/${e.id}">${esc(e.title)}</a></h2>
        <p class="meta">${esc(formatDate(e.starts_at))} · ${esc(e.location)}</p>
        ${count(e)}
      </li>`,
    )
    .join('');

export function listPage({ upcoming, past }, notice) {
  return layout(
    'Events',
    `${banner('success', notice)}<h1>Events</h1>
    ${upcoming.length ? `<ul class="list">${cards(upcoming)}</ul>` : '<p>No upcoming events. <a href="/events/new">Create one</a>.</p>'}
    ${past.length ? `<h2>Past events</h2><ul class="list past">${cards(past)}</ul>` : ''}`,
  );
}

export function eventFormPage({ id, values = {}, errors = {} }) {
  const heading = id ? 'Edit event' : 'Create event';
  return layout(
    heading,
    `<h1>${heading}</h1>
    ${Object.keys(errors).length ? banner('error', 'Please fix the highlighted fields.') : ''}
    <form class="card" method="post" action="${id ? `/events/${id}` : '/events'}" novalidate>
      ${input('Title', 'title', values, errors, `maxlength="${LIMITS.title}"`)}
      <label>Description
        <textarea name="description" rows="5" required maxlength="${LIMITS.description}" ${invalid(errors, 'description')}>
${esc(values.description)}</textarea>
        ${fieldError(errors, 'description')}
      </label>
      ${input('Date and time', 'starts_at', values, errors, 'type="datetime-local"')}
      ${input('Location', 'location', values, errors, `maxlength="${LIMITS.location}"`)}
      ${input('Capacity', 'capacity', values, errors, `type="number" min="1" max="${LIMITS.capacity}" step="1"`)}
      <div class="actions"><button>${id ? 'Save changes' : 'Create event'}</button>
      <a href="${id ? `/events/${id}` : '/'}">Cancel</a></div>
    </form>`,
  );
}

export function eventPage({ event, attendees, values = {}, errors = {}, notice, error, closed = false }) {
  const full = event.yes_count >= event.capacity;
  const radio = (value, label) =>
    `<label class="choice"><input type="radio" name="status" value="${value}" required ${values.status === value ? 'checked' : ''}> ${label}</label>`;
  return layout(
    event.title,
    `${banner('success', notice)}${banner('error', error)}
    <article class="card">
      <h1>${esc(event.title)}</h1>
      <p class="meta">${esc(formatDate(event.starts_at))} · ${esc(event.location)}</p>
      <p class="description">${esc(event.description)}</p>
      ${count(event)}
      <div class="actions">
        <a href="/events/${event.id}/edit">Edit</a>
        <form method="post" action="/events/${event.id}/delete" data-confirm="Delete this event and all its RSVPs?">
          <button class="danger">Delete</button>
        </form>
      </div>
    </article>

    <section class="card">
      <h2>RSVP</h2>
      ${closed ? '<p><strong>This event has started.</strong> RSVPs are closed.</p>' : `
      <p data-full-note ${full ? '' : 'hidden'}><strong>Event full.</strong> New “yes” RSVPs are closed. You can still reply “no”, or update an existing RSVP using the same email.</p>
      <form method="post" action="/events/${event.id}/rsvps" novalidate>
        ${input('Name', 'name', values, errors, `maxlength="${LIMITS.name}" autocomplete="name"`)}
        ${input('Email', 'email', values, errors, `type="email" maxlength="${LIMITS.email}" autocomplete="email"`)}
        <fieldset ${invalid(errors, 'status')}><legend>Will you attend?</legend>
          ${radio('yes', 'Yes')}${radio('no', 'No')}
          ${fieldError(errors, 'status')}
        </fieldset>
        <button>Send RSVP</button>
      </form>`}
    </section>

    <section class="card">
      <h2>Who’s coming</h2>
      ${attendees.length ? `<ul>${attendees.map((a) => `<li>${esc(a.name)}</li>`).join('')}</ul>` : '<p>No one yet.</p>'}
    </section>`,
  );
}

export const errorPage = (title, message) =>
  layout(title, `<h1>${esc(title)}</h1><p>${esc(message)}</p><p><a href="/">Back to events</a></p>`);

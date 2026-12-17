import express from 'express';
import { fileURLToPath } from 'node:url';
import { EventFullError } from './db.js';
import { validateEvent, validateRsvp } from './validate.js';
import * as views from './views.js';

const NOTICES = {
  created: 'Event created.',
  saved: 'Changes saved.',
  deleted: 'Event deleted.',
  rsvp: 'Thanks, your RSVP has been recorded.',
  changed: 'Your RSVP has been updated.',
};

export function createApp(store) {
  const app = express();
  app.disable('x-powered-by');
  app.use(express.static(fileURLToPath(new URL('../public', import.meta.url))));

  // Refuse form posts sent from other websites.
  app.use((req, res, next) => {
    if (req.method === 'POST' && req.get('sec-fetch-site') === 'cross-site')
      return res.status(403).send(views.errorPage('Request blocked', 'Please submit the form from this site.'));
    next();
  });
  app.use(express.urlencoded({ extended: false, limit: '20kb' }));

  const notFound = (res) =>
    res.status(404).send(views.errorPage('Not found', 'That page or event does not exist. It may have been deleted.'));

  app.param('id', (req, res, next, id) => {
    req.event = /^[1-9]\d{0,14}$/.test(id) ? store.getEvent(Number(id)) : undefined;
    if (!req.event) return notFound(res);
    next();
  });

  const showEvent = (res, event, extra = {}) =>
    res.send(views.eventPage({ event, attendees: store.listAttendees(event.id), ...extra }));

  app.get('/', (req, res) => res.send(views.listPage(store.listEvents(), NOTICES[req.query.notice])));
  app.get('/events/new', (req, res) => res.send(views.eventFormPage({})));

  app.get('/api/events', (req, res) => {
    res.set('Cache-Control', 'no-store');
    res.json(store.listEvents().map(({ id, capacity, yes_count }) => ({ id, capacity, yes: yes_count })));
  });

  app.post('/events', (req, res) => {
    const { values, errors, data } = validateEvent(req.body);
    if (Object.keys(errors).length) return res.status(422).send(views.eventFormPage({ values, errors }));
    res.redirect(303, `/events/${store.createEvent(data)}?notice=created`);
  });

  app.get('/events/:id', (req, res) => showEvent(res, req.event, { notice: NOTICES[req.query.notice] }));

  app.get('/events/:id/edit', (req, res) =>
    res.send(views.eventFormPage({ id: req.event.id, values: req.event })),
  );

  app.post('/events/:id', (req, res) => {
    const { id, yes_count } = req.event;
    const { values, errors, data } = validateEvent(req.body);
    if (!Object.keys(errors).length) {
      if (store.updateEvent(id, data)) return res.redirect(303, `/events/${id}?notice=saved`);
      errors.capacity = `Capacity cannot be lower than the ${yes_count} people already attending.`;
    }
    res.status(422).send(views.eventFormPage({ id, values, errors }));
  });

  app.post('/events/:id/delete', (req, res) => {
    store.deleteEvent(req.event.id);
    res.redirect(303, '/?notice=deleted');
  });

  app.post('/events/:id/rsvps', (req, res) => {
    const { id } = req.event;
    const { values, errors, data } = validateRsvp(req.body);
    if (Object.keys(errors).length) {
      res.status(422);
      return showEvent(res, req.event, { values, errors, error: 'Please fix the highlighted fields.' });
    }
    try {
      const outcome = store.saveRsvp(id, data);
      res.redirect(303, `/events/${id}?notice=${outcome === 'updated' ? 'changed' : 'rsvp'}`);
    } catch (err) {
      if (!(err instanceof EventFullError)) throw err;
      res.status(409);
      showEvent(res, store.getEvent(id), { values, error: 'Event full. Your “yes” RSVP was not recorded.' });
    }
  });

  app.use((req, res) => notFound(res));

  app.use((err, req, res, next) => {
    const status = err.status ?? 500;
    if (status >= 500) console.error(err);
    res.status(status).send(views.errorPage('Something went wrong', 'Your request could not be completed. Please try again.'));
  });

  return app;
}

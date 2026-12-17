import { fileURLToPath } from 'node:url';
import { createApp } from './app.js';
import { openStore } from './db.js';

const port = Number(process.env.PORT ?? 3000);
const host = process.env.HOST ?? '127.0.0.1';
const file = process.env.DB_FILE ?? fileURLToPath(new URL('../data/rsvp.db', import.meta.url));

createApp(openStore(file)).listen(port, host, (err) => {
  if (err) throw err;
  console.log(`Event RSVP running at http://${host}:${port}`);
});

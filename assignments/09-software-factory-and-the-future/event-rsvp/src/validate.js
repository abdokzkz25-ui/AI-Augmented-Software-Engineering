const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
export const LIMITS = { title: 120, description: 2000, location: 200, name: 100, email: 254, capacity: 100000 };

const text = (value) => (typeof value === 'string' ? value.trim() : '');

function requireText(values, errors, key, label) {
  if (!values[key]) errors[key] = `${label} is required.`;
  else if (values[key].length > LIMITS[key]) errors[key] = `${label} must be ${LIMITS[key]} characters or fewer.`;
}

// Matches the <input type="datetime-local"> format and rejects dates like 31 February.
function isDateTime(value) {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value)) return false;
  const date = new Date(`${value}Z`);
  return !Number.isNaN(date.getTime()) && date.toISOString().startsWith(value);
}

export function validateEvent(body = {}) {
  const values = {
    title: text(body.title),
    // Browsers submit line breaks as CRLF, but count them as one character for maxlength.
    description: text(body.description).replace(/\r\n/g, '\n'),
    starts_at: text(body.starts_at),
    location: text(body.location),
    capacity: text(body.capacity),
  };
  const errors = {};
  requireText(values, errors, 'title', 'Title');
  requireText(values, errors, 'description', 'Description');
  requireText(values, errors, 'location', 'Location');
  if (!values.starts_at) errors.starts_at = 'Date and time are required.';
  else if (!isDateTime(values.starts_at)) errors.starts_at = 'Enter a valid date and time.';

  const capacity = Number(values.capacity);
  if (!values.capacity) errors.capacity = 'Capacity is required.';
  else if (!/^\d+$/.test(values.capacity) || capacity < 1 || capacity > LIMITS.capacity)
    errors.capacity = `Capacity must be a whole number from 1 to ${LIMITS.capacity}.`;

  return { values, errors, data: { ...values, capacity } };
}

export function validateRsvp(body = {}) {
  const values = { name: text(body.name), email: text(body.email), status: text(body.status) };
  const errors = {};
  requireText(values, errors, 'name', 'Name');
  requireText(values, errors, 'email', 'Email');
  if (!errors.email && !EMAIL.test(values.email)) errors.email = 'Enter a valid email address, like sam@example.com.';
  if (!['yes', 'no'].includes(values.status)) errors.status = 'Choose yes or no.';
  return { values, errors, data: { ...values, email: values.email.toLowerCase() } };
}

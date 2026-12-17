for (const form of document.querySelectorAll('form[data-confirm]')) {
  form.addEventListener('submit', (e) => {
    if (!confirm(form.dataset.confirm)) e.preventDefault();
  });
}

// Keep the attendance counts current without reloading the page.
async function refreshCounts() {
  const counts = document.querySelectorAll('.count[data-event-id]');
  if (!counts.length || document.hidden) return;
  try {
    const res = await fetch('/api/events');
    if (!res.ok) return;
    const events = new Map((await res.json()).map((e) => [String(e.id), e]));
    for (const el of counts) {
      const event = events.get(el.dataset.eventId);
      if (!event) continue;
      const full = event.yes >= event.capacity;
      el.querySelector('[data-yes]').textContent = event.yes;
      el.querySelector('[data-capacity]').textContent = event.capacity;
      el.querySelector('[data-full]').hidden = !full;
      const note = document.querySelector('[data-full-note]');
      if (note) note.hidden = !full;
    }
  } catch {
    // Server unreachable: try again on the next tick.
  }
}

setInterval(refreshCounts, 3000);

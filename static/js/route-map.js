// The route map. Every word and photo is already in the page; this draws the map and shows the right part.
const box = document.getElementById('route-map');
const { places, lines } = JSON.parse(document.getElementById('route-data').textContent);
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
const css = getComputedStyle(document.documentElement);
const colour = (name) => css.getPropertyValue(name).trim();

const map = L.map(box, { scrollWheelZoom: false, zoomControl: false, zoomSnap: .5 });
L.control.zoom({ zoomInTitle: box.dataset.in, zoomOutTitle: box.dataset.out }).addTo(map);
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
  maxZoom: 18, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  referrerPolicy: 'strict-origin-when-cross-origin', // OpenStreetMap needs to know which site is asking
}).addTo(map);
// The wheel scrolls the page until someone is using the map
map.on('click focus', () => map.scrollWheelZoom.enable());
box.addEventListener('mouseleave', () => map.scrollWheelZoom.disable());

// A charcoal road with a white dashed middle. Roads and flights are thinner and broken.
const road = [];
lines.forEach(({ day, by, points }) => {
  const look = { lineJoin: 'round', lineCap: 'round', interactive: false };
  if (by === 'walk') {
    const edge = L.polyline(points, { ...look, color: colour('--text'), weight: 9 }).addTo(map);
    road.push({ day, edge, rest: { color: colour('--text') }, chosen: { color: colour('--primary') } });
  } else {
    const edge = L.polyline(points, { ...look, color: colour('--muted'), weight: 3, dashArray: by === 'fly' ? '2 9' : '10 8' }).addTo(map);
    road.push({ day, edge, rest: { color: colour('--muted'), weight: 3 }, chosen: { color: colour('--primary'), weight: 5 } });
  }
});
const middle = lines.filter((x) => x.by === 'walk').map((x) => L.polyline(x.points, { color: '#fff', weight: 2, dashArray: '7 8', interactive: false }).addTo(map));

// Numbered markers
const pin = '<svg viewBox="0 0 36 48" aria-hidden="true"><path d="M18 47C12 36 1 29 1 18a17 17 0 0 1 34 0c0 11-11 18-17 29Z"/><circle cx="18" cy="18" r="11.5"/></svg>';
const markers = places.map((place, n) => {
  const shown = document.createElement('div');
  shown.className = place.days.length ? 'pin' : 'dot';
  shown.style.setProperty('--wait', `${n * 60}ms`);
  if (place.days.length) shown.innerHTML = `${pin}<b></b>${place.days.length > 1 ? `<i>+${place.days.length - 1}</i>` : ''}`;
  const name = document.createElement('span');
  name.className = 'pin-name';
  name.textContent = place.name;
  if (place.start || place.end) {
    const note = document.createElement('small');
    note.textContent = place.start ? box.dataset.start : box.dataset.finish;
    name.append(note);
    shown.classList.add('edge');
  }
  shown.append(name);
  const title = place.days.length ? `${box.dataset.day} ${place.days.join(', ')}: ${place.name}` : place.name;
  const marker = L.marker(place.at, {
    title, alt: title, riseOnHover: true, zIndexOffset: place.days.length ? 500 : 0,
    icon: L.divIcon({ className: 'stop-marker', html: shown, iconSize: [44, 48], iconAnchor: place.days.length ? [22, 47] : [22, 24] }),
  }).addTo(map);
  const entry = { place, marker, shown, name, day: place.days[0] };
  // Pressing a marker again moves to the next day spent there
  marker.on('click', () => {
    const days = place.days;
    const next = days.length && shown.classList.contains('chosen') ? days[(days.indexOf(entry.day) + 1) % days.length] : days[0];
    choose(next ? `day-${next}` : place.key);
  });
  number(entry);
  return entry;
});
function number(entry) {
  const label = entry.shown.querySelector('b');
  if (label) label.textContent = entry.day;
}

// Hide names that would sit on top of each other
function tidyNames() {
  const taken = [];
  const size = map.getSize();
  const rank = (m) => (m.shown.classList.contains('chosen') ? 0 : m.place.start || m.place.end ? 1 : m.place.days.length ? 2 : 3);
  [...markers].sort((a, b) => rank(a) - rank(b)).forEach((m) => {
    const at = map.latLngToContainerPoint(m.place.at);
    m.name.classList.toggle('left', at.x + m.name.offsetWidth + 26 > size.x);
    const r = m.name.getBoundingClientRect();
    const clash = taken.some((t) => r.left < t.right && r.right > t.left && r.top < t.bottom && r.bottom > t.top);
    m.name.classList.toggle('away', clash);
    if (!clash) taken.push(r);
  });
}

const cards = [...document.querySelectorAll('.day-card')];
const panel = document.querySelector('.route-panel');
function choose(key, move = true) {
  const day = key.startsWith('day-') ? Number(key.slice(4)) : null;
  panel.querySelectorAll('.stop').forEach((stop) => { stop.hidden = stop.id !== key; });
  panel.scrollTop = 0;
  cards.forEach((card) => {
    const on = card.dataset.key === key;
    card.classList.toggle('chosen', on);
    card.querySelector('button').setAttribute('aria-pressed', on);
  });
  markers.forEach((m) => {
    const on = day ? m.place.days.includes(day) : m.place.key === key;
    m.shown.classList.toggle('chosen', on);
    m.marker.setZIndexOffset(on ? 1000 : m.place.days.length ? 500 : 0);
    m.day = on && day ? day : m.place.days[0];
    number(m);
    if (on && move) map.panInside(m.place.at, { padding: [90, 90], animate: !calm });
  });
  road.forEach((r) => {
    const on = r.day === day;
    r.edge.setStyle(on ? r.chosen : r.rest);
    if (on) r.edge.bringToFront();
  });
  middle.forEach((m) => m.bringToFront());
  tidyNames();
}
cards.forEach((card) => card.querySelector('button').addEventListener('click', () => {
  choose(card.dataset.key);
  document.querySelector('.route-view').scrollIntoView({ behavior: calm ? 'auto' : 'smooth', block: 'start' });
}));

// Start with the walk in view. Long drives and flights are a zoom away.
const walked = lines.filter((x) => x.by === 'walk').flatMap((x) => x.points);
const whole = L.latLngBounds(walked.length ? walked : places.map((p) => p.at));
const fit = (animate) => map.fitBounds(whole, { paddingTopLeft: [76, 62], paddingBottomRight: [46, 30], maxZoom: 14, animate });
fit(false);
const Home = L.Control.extend({
  onAdd() {
    const button = L.DomUtil.create('button', 'route-all');
    button.type = 'button';
    button.title = box.dataset.all;
    button.setAttribute('aria-label', box.dataset.all);
    button.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/></svg>';
    L.DomEvent.disableClickPropagation(button);
    button.addEventListener('click', () => fit(!calm));
    return button;
  },
});
new Home({ position: 'topleft' }).addTo(map);
map.on('zoomend resize', tidyNames);
if (cards.length) choose(cards[0].dataset.key, false);
if (document.fonts) document.fonts.ready.then(tidyNames);

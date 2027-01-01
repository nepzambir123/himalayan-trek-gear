// Menu on small screens
const toggle = document.getElementById('menu-toggle');
const nav = document.getElementById('site-nav');
function openMenu(open) {
  nav.classList.toggle('open', open);
  toggle.setAttribute('aria-expanded', open);
}
toggle.addEventListener('click', () => openMenu(!nav.classList.contains('open')));
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && nav.classList.contains('open')) { openMenu(false); toggle.focus(); }
});

// The forecast comes after the page, and stays hidden if there is none
const weather = document.getElementById('weather');
if (weather) {
  fetch(weather.dataset.url).then((r) => (r.ok ? r.text() : '')).then((html) => {
    if (html.trim()) { weather.innerHTML = html; weather.hidden = false; }
  }).catch(() => {});
}

// Price calculator: the server works out every price, this only asks again after a change
const calculator = document.getElementById('calculator');
if (calculator) {
  let latest = 0;
  calculator.addEventListener('change', async () => {
    const turn = ++latest;
    const url = '?' + new URLSearchParams(new FormData(calculator));
    try {
      const reply = await fetch(url);
      if (!reply.ok) return;
      const page = new DOMParser().parseFromString(await reply.text(), 'text/html');
      if (turn !== latest) return; // a newer change is on its way
      document.getElementById('result').innerHTML = page.getElementById('result').innerHTML;
      history.replaceState(null, '', url);
    } catch { /* the button still works */ }
  });
}

// Gallery photos open large. Without this script they open as plain pictures.
const viewer = document.getElementById('viewer');
if (viewer) {
  document.querySelectorAll('[data-photo]').forEach((link) => link.addEventListener('click', (e) => {
    e.preventDefault();
    const small = link.querySelector('img');
    viewer.querySelector('img').src = link.href;
    viewer.querySelector('img').alt = small.alt;
    viewer.querySelector('p').textContent = small.alt;
    viewer.showModal();
  }));
  viewer.addEventListener('click', (e) => { if (e.target === viewer) viewer.close(); });
}

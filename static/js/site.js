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
  let album = [];
  let at = 0;
  const show = (n) => {
    at = (n + album.length) % album.length;
    const small = album[at].querySelector('img');
    viewer.querySelector('img').src = album[at].href;
    viewer.querySelector('img').alt = small.alt;
    viewer.querySelector('p').textContent = small.alt;
    viewer.querySelectorAll('.viewer-move').forEach((b) => { b.hidden = album.length < 2; });
  };
  document.querySelectorAll('[data-photo]').forEach((link) => link.addEventListener('click', (e) => {
    e.preventDefault();
    album = [...link.closest('[data-album]').querySelectorAll('[data-photo]')];
    show(album.indexOf(link));
    viewer.showModal();
  }));
  viewer.addEventListener('click', (e) => {
    if (e.target === viewer) viewer.close();
    if (e.target.dataset.move) show(at + Number(e.target.dataset.move));
  });
  viewer.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowLeft') show(at - 1);
    if (e.key === 'ArrowRight') show(at + 1);
  });
}

// Photos of one place, side by side. They can also be swiped.
document.querySelectorAll('.album').forEach((album) => {
  const strip = album.querySelector('.album-strip');
  const count = album.querySelector('.album-count');
  const now = () => Math.round(strip.scrollLeft / (strip.clientWidth || 1));
  album.querySelectorAll('.album-move').forEach((button) => button.addEventListener('click', () => {
    const all = strip.children.length;
    strip.scrollTo({ left: ((now() + Number(button.dataset.move) + all) % all) * strip.clientWidth });
  }));
  if (count) strip.addEventListener('scroll', () => { count.textContent = `${now() + 1} / ${strip.children.length}`; });
});

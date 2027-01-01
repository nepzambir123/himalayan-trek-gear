const nav = document.getElementById('portal-nav');
const menu = document.getElementById('menu-button');
const shade = document.getElementById('nav-shade');
function showMenu(open) {
  document.body.classList.toggle('nav-open', open);
  menu.setAttribute('aria-expanded', open);
  shade.hidden = !open;
}
if (nav && menu) {
  menu.addEventListener('click', () => {
    showMenu(!document.body.classList.contains('nav-open'));
    if (document.body.classList.contains('nav-open')) nav.querySelector('a').focus();
  });
  shade.addEventListener('click', () => showMenu(false));
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && document.body.classList.contains('nav-open')) { showMenu(false); menu.focus(); }
  });
  nav.querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest' });
}
document.querySelectorAll('[data-go]').forEach((s) => s.addEventListener('change', () => { location.search = s.value; }));
document.querySelectorAll('[data-print]').forEach((b) => b.addEventListener('click', () => print()));

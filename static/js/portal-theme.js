// The portal is white until someone chooses dark. Runs before Django's own theme script.
if (!localStorage.getItem('portal-theme')) {
  localStorage.setItem('theme', 'light');
  localStorage.setItem('portal-theme', 'set');
}

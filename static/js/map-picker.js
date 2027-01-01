// Admin: set a place's position by clicking the map or dragging its marker.
window.addEventListener('load', () => {
  const [lat, lng] = ['id_latitude', 'id_longitude'].map((id) => document.getElementById(id));
  const section = document.querySelector('.map-position');
  if (!lat || !lng || !section || !window.L) return;
  const box = document.createElement('div');
  box.className = 'map-picker';
  section.append(box);
  const typed = () => (lat.value && lng.value && Math.abs(lat.value) <= 90 && Math.abs(lng.value) <= 180 ? [Number(lat.value), Number(lng.value)] : null);
  const map = L.map(box).setView(typed() || [28.2, 84.2], typed() ? 13 : 7);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 18, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>', referrerPolicy: 'strict-origin-when-cross-origin',
  }).addTo(map);
  const marker = L.marker(typed() || [0, 0], { draggable: true, icon: L.divIcon({ className: 'picker-pin', iconSize: [28, 28] }) });
  if (typed()) marker.addTo(map);
  function put(at) {
    const spot = at.wrap();
    lat.value = spot.lat.toFixed(6);
    lng.value = spot.lng.toFixed(6);
    marker.setLatLng(spot).addTo(map);
  }
  map.on('click', (e) => put(e.latlng));
  marker.on('dragend', () => put(marker.getLatLng()));
  [lat, lng].forEach((field) => field.addEventListener('change', () => {
    if (typed()) { marker.setLatLng(typed()).addTo(map); map.panTo(typed()); }
  }));
});

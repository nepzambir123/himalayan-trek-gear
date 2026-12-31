// Shows the total for the chosen area. The server works it out again when the order is placed.
const fees = JSON.parse(document.getElementById('fees').textContent);
const total = document.getElementById('total');
const area = document.getElementById('id_area');
const money = (n) => 'NPR ' + n.toLocaleString('en-IN');
function showTotal() {
  const subtotal = Number(total.dataset.subtotal);
  total.textContent = area.value in fees ? money(subtotal + fees[area.value]) : money(subtotal) + ' + delivery';
}
area.addEventListener('change', showTotal);
showTotal();

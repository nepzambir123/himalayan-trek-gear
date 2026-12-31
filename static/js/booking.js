// Price per person x people. The server works it out again when the booking is saved.
const total = document.getElementById('trek-total');
const people = document.getElementById('id_people');
function showTotal() {
  const n = Number(people.value);
  const valid = Number.isInteger(n) && n >= 1 && n <= 20;
  total.textContent = valid ? 'NPR ' + (total.dataset.price * n).toLocaleString('en-IN') : 'Choose 1 to 20 people';
}
people.addEventListener('input', showTotal);
showTotal();

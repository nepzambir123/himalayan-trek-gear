// Shows the total before booking. The server works it out again from the saved prices.
const form = document.getElementById('booking-form');
const box = document.getElementById('trek-total');
const people = document.getElementById('id_people');
const options = [...form.querySelectorAll('.choice')].map(label => ({
  radio: label.querySelector('input'), price: Number(label.dataset.price), min: Number(label.dataset.min), max: Number(label.dataset.max),
}));
const npr = n => 'NPR ' + n.toLocaleString('en-IN');
const write = (name, text) => { box.querySelector(`[data-${name}]`).textContent = text; };
const totalOf = (o, n) => (o.radio.value === 'group' ? o.price : o.price * n);
const fits = (o, n) => Number.isInteger(n) && n >= o.min && n <= o.max;

function showTotal() {
  const chosen = options.find(o => o.radio.checked) || options[0];
  const n = Number(people.value);
  people.min = chosen.min;
  people.max = chosen.max;
  if (!fits(chosen, n)) {
    write('sum', `${box.dataset.range} ${chosen.min} - ${chosen.max}`);
    write('total', '');
    write('tip', '');
    return;
  }
  const total = totalOf(chosen, n);
  write('sum', chosen.radio.value === 'group' ? box.dataset.fixed : `${npr(chosen.price)} x ${n}`);
  write('total', npr(total));
  const other = options.find(o => o !== chosen && fits(o, n) && totalOf(o, n) < total);
  write('tip', `${box.dataset.about} $${Math.round(total / box.dataset.rate).toLocaleString('en-US')}.` + (other
    ? ` ${box.dataset.cheaper} ${npr(totalOf(other, n))}.` : ''));
}
form.addEventListener('input', showTotal);
// Another trek has other prices and dates, so ask the server for them. What was typed is kept.
document.getElementById('id_trek').addEventListener('change', () => form.submit());
window.addEventListener('pageshow', showTotal);
showTotal();

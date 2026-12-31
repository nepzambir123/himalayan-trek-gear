"""The cart is kept in the session as {key: quantity}. Prices always come from the database."""
import json

from .models import Product


def make_key(pk, size='', colour=''):
    return json.dumps([pk, size, colour])


def cart_lines(request):
    saved = request.session.get('cart', {})
    keys = {key: json.loads(key) for key in saved}
    products = Product.objects.filter(active=True).prefetch_related('images').in_bulk({k[0] for k in keys.values()})
    lines = []
    for key, (pk, size, colour) in keys.items():
        p = products.get(pk)
        if p and size in (p.size_list or ['']) and colour in (p.colour_list or ['']):
            lines.append({'key': key, 'product': p, 'size': size, 'colour': colour,
                          'quantity': saved[key], 'total': p.price_npr * saved[key]})
    return lines


def quantity_of(cart, pk, skip=None):
    return sum(q for key, q in cart.items() if key != skip and json.loads(key)[0] == pk)


def cart_count(request):
    return {'cart_count': sum(request.session.get('cart', {}).values())}

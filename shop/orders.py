from django.db import transaction
from django.db.models import F

from .models import Order, OrderItem, Product


class OutOfStock(Exception):
    pass


@transaction.atomic
def place_order(user, token, lines, details):
    """Save the order and take the stock together, or do neither."""
    area = details['area']
    order = Order.objects.create(
        user=user, token=token, name=details['name'], phone=details['phone'], address=details['address'],
        payment_method=details.get('payment', Order.Method.COD),
        delivery_area=area.name, delivery_fee_npr=area.fee_npr,
        total_npr=sum(line['total'] for line in lines) + area.fee_npr)
    for line in lines:
        p, n = line['product'], line['quantity']
        if not Product.objects.filter(pk=p.pk, active=True, stock__gte=n).update(stock=F('stock') - n):
            raise OutOfStock(p.name)
        OrderItem.objects.create(order=order, product=p, product_name=p.name, size=line['size'],
                                 colour=line['colour'], unit_price_npr=p.price_npr, quantity=n)
    return order


@transaction.atomic
def cancel_order(order):
    """Cancel once and return the stock."""
    cancelled = Order.Status.CANCELLED
    if Order.objects.filter(pk=order.pk).exclude(status=cancelled).update(status=cancelled):
        for item in order.items.exclude(product=None):
            Product.objects.filter(pk=item.product_id).update(stock=F('stock') + item.quantity)

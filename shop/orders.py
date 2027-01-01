from django.db import transaction
from django.db.models import F

from . import notices
from .models import Coupon, Order, OrderItem, Product


class OutOfStock(Exception):
    pass


class CouponProblem(Exception):
    pass


@transaction.atomic
def place_order(user, token, lines, details, coupon=None):
    """Save the order and take the stock together, or do neither."""
    area = details['area']
    subtotal, discount = sum(line['total'] for line in lines), 0
    if coupon:
        coupon = Coupon.objects.select_for_update().filter(pk=coupon.pk).first()  # one at a time, so a limit cannot be passed
        why = coupon.problem(subtotal) if coupon else 'This coupon no longer exists.'
        if why:
            raise CouponProblem(why)
        discount = coupon.discount_for(subtotal)
    order = Order.objects.create(
        user=user, token=token, name=details['name'], phone=details['phone'], address=details['address'],
        payment_method=details.get('payment', Order.Method.COD),
        delivery_area=area.name, delivery_fee_npr=area.fee_npr,
        coupon=coupon, discount_npr=discount, total_npr=subtotal - discount + area.fee_npr)
    for line in sorted(lines, key=lambda x: x['product'].pk):  # same sequence every time, so two orders cannot block each other
        p, n = line['product'], line['quantity']
        if not Product.objects.filter(pk=p.pk, active=True, stock__gte=n).update(stock=F('stock') - n):
            raise OutOfStock(p.name)
        OrderItem.objects.create(order=order, product=p, product_name=p.name, size=line['size'],
                                 colour=line['colour'], unit_price_npr=p.price_now, quantity=n)
    return order


@transaction.atomic
def cancel_order(order):
    """Cancel once and return the stock."""
    cancelled = Order.Status.CANCELLED
    if Order.objects.filter(pk=order.pk).exclude(status=cancelled).update(status=cancelled):
        notices.tell('order_cancelled', order=order)
        for item in order.items.exclude(product=None).order_by('product_id'):
            Product.objects.filter(pk=item.product_id).update(stock=F('stock') + item.quantity)

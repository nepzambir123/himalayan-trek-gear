"""The printable invoice. Staff and the customer see the same one."""
from .models import Order, Payment, ShopInfo


def lines(thing):
    """What is charged, as (item, quantity, price of one, amount)."""
    if isinstance(thing, Order):
        rows = [(', '.join(filter(None, [i.product_name, i.size, i.colour])), i.quantity, i.unit_price_npr, i.line_total) for i in thing.items.all()]
        if thing.discount_npr:
            rows.append((f'Coupon {thing.coupon or ""}'.strip(), '', '', -thing.discount_npr))
        return rows + [(f'Delivery, {thing.delivery_area}', '', '', thing.delivery_fee_npr)]
    what = f'{thing.package_name}, {thing.date:%d %b %Y} to {thing.last_day:%d %b %Y}'
    if thing.is_group:
        return [(f'{what}, group package for {thing.people} people', 1, thing.price_npr, thing.total_npr)]
    return [(what, thing.people, thing.price_npr, thing.total_npr)]


def context(thing):
    code = 'OR' if isinstance(thing, Order) else 'TB'
    return {'x': thing, 'number': f'{code}-{thing.pk:05}', 'lines': lines(thing), 'shop': ShopInfo.objects.first(),
            'payments': thing.payments.filter(status=Payment.Status.VERIFIED).order_by('verified_at')}

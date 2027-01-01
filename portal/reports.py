"""Every figure on the dashboard and in the reports, worked out from the database.

Sales are the value of orders that were not cancelled. Revenue is money really received, minus refunds.
"""
from dataclasses import dataclass, field
from datetime import timedelta

from django.db.models import Count, F, Q, Sum
from django.db.models.functions import TruncDay, TruncMonth, TruncWeek
from django.utils import timezone

from shop.models import Order, OrderItem, Payment
from treks.models import Booking

TRUNC = {'day': TruncDay, 'week': TruncWeek, 'month': TruncMonth}


@dataclass
class Report:
    title: str
    note: str
    columns: list
    rows: list
    money: set  # the columns that are rupees
    chart: list = field(default_factory=list)
    chart_title: str = ''
    chart_money: bool = True

    @property
    def totals(self):
        return ['Total'] + [sum(row[n] for row in self.rows) for n in range(1, len(self.columns))]


def next_month(day):
    return (day.replace(day=1) + timedelta(days=32)).replace(day=1)


def periods(start, end, each):
    """Every period between two dates, so quiet days show as zero and are not skipped."""
    day = start if each == 'day' else start - timedelta(days=start.weekday()) if each == 'week' else start.replace(day=1)
    while day <= end:
        yield day
        day = next_month(day) if each == 'month' else day + timedelta(days=7 if each == 'week' else 1)


def name(day, each):
    return day.strftime('%b %Y') if each == 'month' else ('Week of ' if each == 'week' else '') + day.strftime('%d %b %Y')


def short(day, each):
    return day.strftime('%b %y') if each == 'month' else day.strftime('%d %b')


def between(rows, column, start, end):
    return rows.filter(**{f'{column}__date__gte': start, f'{column}__date__lte': end})


def by_period(rows, column, start, end, each, **sums):
    found = (between(rows, column, start, end).annotate(period=TRUNC[each](column)).order_by('period').values('period').annotate(**sums))
    return {timezone.localtime(row['period']).date(): row for row in found}


def sold_orders():
    return Order.objects.exclude(status=Order.Status.CANCELLED)


def live_bookings():
    return Booking.objects.exclude(status=Booking.Status.CANCELLED)


def verified():
    return Payment.objects.filter(status=Payment.Status.VERIFIED)


MONEY_IN, MONEY_OUT = Q(kind=Payment.Kind.PAYMENT), Q(kind=Payment.Kind.REFUND)


def total_revenue(**filters):
    sums = verified().filter(**filters).aggregate(got=Sum('amount_npr', filter=MONEY_IN), back=Sum('amount_npr', filter=MONEY_OUT))
    return (sums['got'] or 0) - (sums['back'] or 0)


def sales(start, end, each):
    found = by_period(sold_orders(), 'created_at', start, end, each, count=Count('id'), total=Sum('total_npr'),
                      delivery=Sum('delivery_fee_npr'), off=Sum('discount_npr'))
    days = [(day, found.get(day, {})) for day in periods(start, end, each)]
    rows = []
    for day, x in days:
        total, delivery, off = x.get('total', 0), x.get('delivery', 0), x.get('off', 0)
        rows.append([name(day, each), x.get('count', 0), total - delivery + off, off, delivery, total])
    return Report('Sales report', 'Orders placed in these dates. Cancelled orders are left out.',
                  ['Period', 'Orders', 'Gear', 'Coupon discount', 'Delivery', 'Total sales'], rows, {2, 3, 4, 5},
                  [(short(day, each), x.get('total', 0)) for day, x in days], 'Sales (NPR)')


def bookings(start, end, each):
    found = by_period(live_bookings(), 'created_at', start, end, each, count=Count('id'), trekkers=Sum('people'), total=Sum('total_npr'))
    days = [(day, found.get(day, {})) for day in periods(start, end, each)]
    return Report('Trek booking report', 'Bookings made in these dates. Cancelled bookings are left out.',
                  ['Period', 'Bookings', 'Trekkers', 'Booking value'],
                  [[name(day, each), x.get('count', 0), x.get('trekkers', 0), x.get('total', 0)] for day, x in days], {3},
                  [(short(day, each), x.get('count', 0)) for day, x in days], 'Bookings', False)


def treks(start, end, each):
    found = (between(live_bookings(), 'created_at', start, end).order_by().values('package__name')
             .annotate(count=Count('id'), trekkers=Sum('people'), total=Sum('total_npr')).order_by('-count', 'package__name'))
    return Report('Popular treks', 'Bookings made in these dates. Cancelled bookings are left out.', ['Trek', 'Bookings', 'Trekkers', 'Booking value'],
                  [[x['package__name'], x['count'], x['trekkers'], x['total']] for x in found], {3})


def products(start, end, each):
    items = between(OrderItem.objects.exclude(order__status=Order.Status.CANCELLED), 'order__created_at', start, end)
    found = (items.order_by().values('product_name').annotate(count=Sum('quantity'), total=Sum(F('unit_price_npr') * F('quantity')))
             .order_by('-total', 'product_name'))
    return Report('Product sales report', 'Gear sold in these dates, before coupon discounts and delivery. Cancelled orders are left out.',
                  ['Product', 'Sold', 'Sales'], [[x['product_name'], x['count'], x['total']] for x in found], {2})


def revenue(start, end, each):
    found = by_period(verified(), 'verified_at', start, end, each, shop=Sum('amount_npr', filter=MONEY_IN & Q(booking=None)),
                      treks=Sum('amount_npr', filter=MONEY_IN & Q(order=None)), back=Sum('amount_npr', filter=MONEY_OUT))
    rows, chart = [], []
    for day in periods(start, end, each):
        x = found.get(day, {})
        shop, trek, back = (x.get(key) or 0 for key in ('shop', 'treks', 'back'))
        rows.append([name(day, each), shop, trek, back, shop + trek - back])
        chart.append((short(day, each), shop + trek - back))
    return Report('Revenue report', 'Verified money received in these dates, minus refunds.',
                  ['Period', 'Gear orders', 'Trek bookings', 'Refunds', 'Revenue'], rows, {1, 2, 3, 4}, chart, 'Revenue (NPR)')


def methods(start, end, each):
    found = (between(verified(), 'verified_at', start, end).order_by().values('method')
             .annotate(count=Count('id'), got=Sum('amount_npr', filter=MONEY_IN), back=Sum('amount_npr', filter=MONEY_OUT)).order_by('method'))
    return Report('Payment report', 'Verified payments and refunds in these dates.', ['Method', 'Transactions', 'Received', 'Refunded', 'Net'],
                  [[Payment.Method(x['method']).label, x['count'], x['got'] or 0, x['back'] or 0, (x['got'] or 0) - (x['back'] or 0)]
                   for x in found], {2, 3, 4})


# People who only record payments, like a trek coordinator, do not see the whole income.
SEE_MONEY = 'shop.change_payment'
# address: (function, permission needed)
REPORTS = {
    'sales': (sales, 'shop.view_order'), 'products': (products, 'shop.view_order'), 'bookings': (bookings, 'treks.view_booking'),
    'treks': (treks, 'treks.view_booking'), 'revenue': (revenue, SEE_MONEY), 'payments': (methods, SEE_MONEY),
}
TITLES = {'sales': 'Sales', 'products': 'Products', 'bookings': 'Bookings', 'treks': 'Popular treks', 'revenue': 'Revenue', 'payments': 'Payments'}


def monthly_revenue():
    """The last 12 months, this one included."""
    today = timezone.localdate()
    start = today.replace(day=1)
    for _ in range(11):
        start = (start - timedelta(days=1)).replace(day=1)
    return revenue(start, today, 'month')


def popular_treks():
    found = live_bookings().order_by().values('package__name').annotate(count=Count('id')).order_by('-count', 'package__name')[:6]
    return [(x['package__name'], x['count']) for x in found]

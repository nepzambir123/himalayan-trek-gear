from django.urls import reverse

from shop.models import Order, Payment, Product, Review, ShopInfo
from treks.models import Booking
from website.models import ContactMessage

from . import charts, reports
from .models import Customer


def dashboard(user):
    """What needs doing and how the business is going. Staff see only what they may open."""
    def can_see(app, model):
        return user.has_perm(f'{app}.view_{model}') or user.has_perm(f'{app}.change_{model}')

    def card(label, hint, model, icon='', **filters):
        url = reverse(f'admin:{model._meta.app_label}_{model._meta.model_name}_changelist', query=filters)
        return {'label': label, 'hint': hint, 'count': model.objects.filter(**filters).count(), 'url': url, 'icon': icon}

    board = {'totals': [], 'cards': [], 'revenue': None, 'orders': None, 'bookings': None}
    if user.has_perm(reports.SEE_MONEY):
        board['revenue'] = reports.total_revenue()
        board['months'] = reports.monthly_revenue()
        board['revenue_chart'] = charts.columns(board['months'].chart)
    if can_see('shop', 'payment'):
        board['cards'].append(card('Payments to verify', 'Recorded by staff', Payment, status__exact=Payment.Status.PENDING))
    if can_see('portal', 'customer'):
        board['totals'].append(card('Total customers', 'People with an account', Customer, 'people'))
    if can_see('shop', 'product'):
        level = getattr(ShopInfo.objects.first(), 'low_stock', 5)
        board['totals'].append(card('Total products', 'In the catalogue', Product, 'box'))
        board['cards'].append(card('Low stock', f'{level} or fewer left', Product, active__exact=1, stock__lte=level))
    if can_see('shop', 'order'):
        board['cards'] += [
            card('New orders', 'Waiting to be confirmed', Order, status__exact=Order.Status.NEW),
            card('Online payments to check', 'Look these up in Khalti or eSewa', Order, payment_status__exact=Order.Payment.REVIEW),
        ]
        board['orders'] = Order.objects.all()[:6]
    if can_see('treks', 'booking'):
        board['totals'] += [card('Trek bookings', 'All bookings', Booking, 'mountain'),
                            card('Confirmed bookings', 'Treks that will run', Booking, 'booking', status__exact=Booking.Status.CONFIRMED)]
        board['cards'].insert(0, card('Pending bookings', 'Waiting for your reply', Booking, status__exact=Booking.Status.NEW))
        board['bookings'] = Booking.objects.all()[:6]
        board['popular'] = charts.bars(reports.popular_treks())
    if can_see('shop', 'review'):
        board['cards'].append(card('Reviews to approve', 'Customers wait to see them', Review, status__exact=Review.Status.PENDING))
    if can_see('website', 'contactmessage'):
        board['cards'].append(card('New messages', 'From the contact page', ContactMessage, answered__exact=0))
    return board

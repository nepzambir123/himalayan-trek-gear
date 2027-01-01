"""Emails to customers about their trek booking."""
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse

from shop.models import ShopInfo

SUBJECTS = {
    'received': 'We have your booking request',
    'confirmed': 'Your trek is confirmed',
    'cancelled': 'Your trek booking is cancelled',
    'changed': 'Your trek booking has changed',
}


def tell_customer(request, booking, what):
    """Email the customer. A mail problem never breaks a booking. True only if a real mail server took it."""
    text = render_to_string('treks/email.txt', {
        'b': booking, 'what': what, 'shop': ShopInfo.objects.first(), 'link': request.build_absolute_uri(reverse('booking', args=[booking.token]))})
    try:
        send_mail(f'{SUBJECTS[what]}: {booking.package_name}', text, None, [booking.email])
    except Exception:  # wrong password, no internet, address refused
        logging.getLogger(__name__).exception('Could not email about %s', booking)
        return False
    return settings.MAIL_READY

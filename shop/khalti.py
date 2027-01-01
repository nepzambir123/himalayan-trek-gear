"""Khalti test payments. See https://docs.khalti.com/khalti-epayment/"""
import json
import logging
import uuid
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from django.conf import settings

from . import payments
from .models import Order, Payment

SANDBOX = 'https://dev.khalti.com/api/v2/epayment/'
CAN_RETRY = {'Expired', 'User canceled'}  # nothing was paid and the link is finished
log = logging.getLogger(__name__)


class KhaltiError(Exception):
    pass


def call(path, data):
    request = Request(SANDBOX + path, json.dumps(data).encode(), {
        'Authorization': f'Key {settings.KHALTI_SECRET_KEY}', 'Content-Type': 'application/json'})
    try:
        try:
            with urlopen(request, timeout=10) as reply:
                body = json.load(reply)
        except HTTPError as error:
            body = json.load(error)  # expired and cancelled payments arrive as HTTP 400
            if error.code != 400 or not isinstance(body, dict) or 'status' not in body:
                log.warning('Khalti %s refused with HTTP %s', path, error.code)
                raise KhaltiError from error
    except (OSError, ValueError) as error:
        raise KhaltiError from error
    if not isinstance(body, dict):
        raise KhaltiError
    return body


def check(order):
    """Ask Khalti about this payment and save the answer. Returns Khalti's status."""
    body = call('lookup/', {'pidx': order.pidx})
    status = body.get('status')
    if status in CAN_RETRY or status in {'Pending', 'Initiated'}:
        return status
    right = (status == 'Completed' and body.get('pidx') == order.pidx and body.get('transaction_id')
             and body.get('total_amount') == order.total_npr * 100 and not body.get('refunded'))
    if not right:
        log.warning('Order %s: Khalti payment needs checking, status %s', order.pk, status)
    # Only an unpaid order changes, so a repeated check cannot undo a payment.
    waiting = Order.objects.filter(pk=order.pk, pidx=order.pidx)
    if right:
        payments.online(order, Payment.Method.KHALTI, body['transaction_id'], waiting, transaction_id=body['transaction_id'])
    else:
        waiting.exclude(payment_status__in=[Order.Payment.PAID, Order.Payment.REFUNDED]).update(payment_status=Order.Payment.REVIEW)
    return status


def start(order, return_url, website_url):
    """Return the page to pay on, or None if there is nothing to pay now."""
    old = order.pidx
    if old:
        status = check(order)
        if status == 'Initiated':
            return order.payment_url
        if status not in CAN_RETRY:
            return None
    body = call('initiate/', {
        'return_url': return_url, 'website_url': website_url, 'amount': order.total_npr * 100,
        'purchase_order_id': f'{order.pk}-{uuid.uuid4().hex[:8]}', 'purchase_order_name': f'Order {order.pk}'})
    pidx, url = body.get('pidx'), str(body.get('payment_url', ''))
    page = urlsplit(url)
    if not pidx or page.scheme != 'https' or not (page.hostname or '').endswith('.khalti.com'):
        raise KhaltiError
    # If two tabs start at once, both use the first saved payment.
    if not Order.objects.filter(pk=order.pk, pidx=old).update(pidx=pidx, payment_url=url):
        order.refresh_from_db()
        return order.payment_url
    return url

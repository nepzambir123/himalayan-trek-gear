"""eSewa test payments (ePay v2).

eSewa's own documentation could not be opened when this was written. The addresses and signature come from several
independent public guides that agree. Try a full sandbox payment, and compare with
https://developer.esewa.com.np/pages/Epay, before moving to real payments.
"""
import base64
import hashlib
import hmac
import json
import logging
import uuid
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode
from urllib.request import urlopen

from django.conf import settings

from . import payments
from .models import Order, Payment

FORM = 'https://rc-epay.esewa.com.np/api/epay/main/v2/form'
STATUS = 'https://rc.esewa.com.np/api/epay/transaction/status/'
CAN_RETRY = {'NOT_FOUND', 'CANCELED'}  # nothing was paid and the payment is finished
log = logging.getLogger(__name__)


class EsewaError(Exception):
    pass


def sign(fields):
    message = ','.join(f'{name}={fields[name]}' for name in fields['signed_field_names'].split(','))
    return base64.b64encode(hmac.new(settings.ESEWA_SECRET_KEY.encode(), message.encode(), hashlib.sha256).digest()).decode()


def check(order):
    """Ask eSewa's server about this payment and save the answer. Returns eSewa's status."""
    query = urlencode({'product_code': settings.ESEWA_PRODUCT_CODE, 'total_amount': order.total_npr, 'transaction_uuid': order.esewa_uuid})
    try:
        with urlopen(f'{STATUS}?{query}', timeout=10) as reply:
            body = json.load(reply)
    except (OSError, ValueError) as error:
        raise EsewaError from error
    if not isinstance(body, dict) or 'status' not in body:
        raise EsewaError
    status = body['status']
    if status in CAN_RETRY or status == 'PENDING':
        return status
    try:
        amount = Decimal(str(body.get('total_amount', '')).replace(',', ''))
    except InvalidOperation:
        amount = None
    waiting = Order.objects.filter(pk=order.pk, esewa_uuid=order.esewa_uuid)
    if (status == 'COMPLETE' and body.get('transaction_uuid') == order.esewa_uuid and body.get('product_code') == settings.ESEWA_PRODUCT_CODE
            and amount == order.total_npr and body.get('ref_id')):
        payments.online(order, Payment.Method.ESEWA, str(body['ref_id'])[:64], waiting)
    else:
        log.warning('Order %s: eSewa payment needs checking, status %s', order.pk, status)
        waiting.exclude(payment_status__in=[Order.Payment.PAID, Order.Payment.REFUNDED]).update(payment_status=Order.Payment.REVIEW)
    return status


def start(order, return_url):
    """Return the form fields to send to eSewa, or None if there is nothing to pay now."""
    old = order.esewa_uuid
    if old and check(order) not in CAN_RETRY:
        return None
    new = f'{order.pk}-{uuid.uuid4().hex[:12]}'
    if not Order.objects.filter(pk=order.pk, esewa_uuid=old).update(esewa_uuid=new):
        return None  # another tab has just started paying
    fields = {
        'amount': order.total_npr, 'tax_amount': 0, 'total_amount': order.total_npr, 'transaction_uuid': new,
        'product_code': settings.ESEWA_PRODUCT_CODE, 'product_service_charge': 0, 'product_delivery_charge': 0,
        'success_url': return_url, 'failure_url': return_url, 'signed_field_names': 'total_amount,transaction_uuid,product_code'}
    return {**fields, 'signature': sign(fields)}

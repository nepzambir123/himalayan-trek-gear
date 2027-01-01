"""Record money received and refunded, and keep each order's payment status in step."""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from . import notices
from .models import Order, Payment


def lock(target):
    """Read the order or booking again and hold it, so two people cannot record the same money at once."""
    return type(target).objects.select_for_update().get(pk=target.pk)


def problem(target, kind, amount):
    """Why this amount cannot be verified, or an empty string."""
    if kind == Payment.Kind.REFUND:
        if amount > target.paid_npr:
            return f'Only NPR {target.paid_npr:,} has been received, so you cannot refund more than that.'
    elif target.status == 'cancelled':
        return f'{target} is cancelled, so it cannot take a payment.'
    elif amount > target.remaining_npr:
        return f'Only NPR {max(target.remaining_npr, 0):,} is still to pay.'
    return ''


def sync(target):
    """Orders store their payment status. Bookings work it out from their payments."""
    if not isinstance(target, Order):
        return
    verified = [p for p in target.payments.all() if p.status == Payment.Status.VERIFIED]
    received = sum(p.amount_npr for p in verified if p.kind == Payment.Kind.PAYMENT)
    refunded = sum(p.amount_npr for p in verified if p.kind == Payment.Kind.REFUND)
    if refunded and refunded >= received:
        status = Order.Payment.REFUNDED
    elif received >= target.total_npr:
        status = Order.Payment.PAID
    elif target.payment_status == Order.Payment.REVIEW:
        return  # an online payment still needs a person to look at it
    else:
        status = Order.Payment.UNPAID
    Order.objects.filter(pk=target.pk).update(payment_status=status)


@transaction.atomic
def verify(payment, user):
    target = lock(payment.target)
    why = problem(target, payment.kind, payment.amount_npr)
    if why:
        raise ValidationError(why)
    if Payment.objects.filter(pk=payment.pk, status=Payment.Status.PENDING).update(
            status=Payment.Status.VERIFIED, verified_by=user, verified_at=timezone.now()):
        sync(target)
        notices.money(payment)


def reject(payment):
    if Payment.objects.filter(pk=payment.pk, status=Payment.Status.PENDING).update(status=Payment.Status.REJECTED):
        notices.tell('payment_rejected', payment=payment)


@transaction.atomic
def receive_cash(order, user):
    """The courier brought back the money for a Cash on Delivery order."""
    order = lock(order)
    if order.payment_method != Order.Method.COD or order.status == Order.Status.CANCELLED or order.remaining_npr <= 0:
        return False
    notices.money(Payment.objects.create(order=order, amount_npr=order.remaining_npr, method=Payment.Method.CASH, status=Payment.Status.VERIFIED,
                                         recorded_by=user, verified_by=user, verified_at=timezone.now()))
    if Order.objects.filter(pk=order.pk).exclude(status=Order.Status.DELIVERED).update(status=Order.Status.DELIVERED):
        notices.tell('order_delivered', order=order)
    sync(lock(order))
    return True


@transaction.atomic
def online(order, method, reference, waiting, **changes):
    """Khalti or eSewa confirmed the full amount. `waiting` picks the order only if it still waits for this payment."""
    if waiting.exclude(payment_status__in=[Order.Payment.PAID, Order.Payment.REFUNDED]).update(
            payment_status=Order.Payment.PAID, **changes):
        notices.money(Payment.objects.create(order=order, amount_npr=order.total_npr, method=method, reference=reference,
                                             status=Payment.Status.VERIFIED, verified_at=timezone.now()))

"""Tell a customer about their own order, trek, payment or review. They read it under Notifications in their account."""
from .models import Notification, Payment


def tell(kind, **about):
    """`about` is one of order, booking, payment or review. A booking made without an account has nobody to tell."""
    thing = next(iter(about.values()))
    owner = thing.target.user_id if isinstance(thing, Payment) else thing.user_id
    if owner:
        Notification.objects.create(user_id=owner, kind=kind, **about)


def money(payment):
    """A payment or refund was verified."""
    tell('payment_refunded' if payment.kind == Payment.Kind.REFUND else 'payment_received', payment=payment)

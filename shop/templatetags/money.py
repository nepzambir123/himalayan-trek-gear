from decimal import ROUND_HALF_UP, Decimal

from django import template
from django.utils.html import format_html
from django.utils.translation import gettext as _

register = template.Library()


@register.filter
def npr(amount):
    """Format whole rupees the Nepali way: 125000 -> NPR 1,25,000."""
    digits = str(int(amount))
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return 'NPR ' + ','.join(groups + [tail])


@register.filter
def grouped(value):
    """Numbers in tables the Nepali way, without the NPR: 1,25,000."""
    if not isinstance(value, int):
        return value
    return ('-' if value < 0 else '') + npr(abs(value))[4:]


@register.filter
def rupees(amount):
    """Like npr, for amounts that can be less than zero."""
    return ('-' if amount < 0 else '') + npr(abs(amount))


@register.filter
def usd(amount, rate):
    """Show rupees as whole US dollars: 16500 -> $110."""
    return f'${(Decimal(amount) / rate).quantize(Decimal(1), ROUND_HALF_UP):,}'


@register.simple_tag(takes_context=True)
def trek_price(context, amount):
    """Trek prices show rupees first, with dollars as a guide, unless the visitor chose dollars."""
    if context.get('currency') == 'usd':
        return format_html('{} <span class="rupees">{}</span>', usd(amount, context['usd_rate']), npr(amount))
    return format_html('{} <span class="rupees">{} {}</span>', npr(amount), _('about'), usd(amount, context['usd_rate']))


@register.simple_tag(takes_context=True)
def price(context, amount):
    """Dollars first, then the rupees the customer really pays. Other way round if the visitor chose rupees."""
    if context.get('currency') == 'npr':
        return format_html('{} <span class="rupees">{} {}</span>', npr(amount), _('about'), usd(amount, context['usd_rate']))
    return format_html('{} <span class="rupees">{}</span>', usd(amount, context['usd_rate']), npr(amount))

@register.filter
def stars(rating):
    """Five stars with some filled in, for a rating like 4.3."""
    full = int(Decimal(rating or 0).quantize(Decimal(1), ROUND_HALF_UP))
    return '\u2605' * full + '\u2606' * (5 - full)

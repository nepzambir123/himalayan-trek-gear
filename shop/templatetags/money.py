from django import template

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

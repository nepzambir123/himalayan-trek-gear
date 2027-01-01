"""Facts about a page in the form search engines read. See https://schema.org"""
import json

from django.utils.safestring import mark_safe


def script(data):
    text = json.dumps({'@context': 'https://schema.org', **data}, ensure_ascii=False)
    # Saved text could hold "</script>", so these characters are written as codes.
    for sign, code in (('<', '\\u003c'), ('>', '\\u003e'), ('&', '\\u0026')):
        text = text.replace(sign, code)
    return mark_safe(text)


def offer(price, available):
    return {'@type': 'Offer', 'price': price, 'priceCurrency': 'NPR', 'availability': f"https://schema.org/{'InStock' if available else 'OutOfStock'}"}


def product(request, p):
    data = {'@type': 'Product', 'name': p.name, 'description': p.description, 'category': p.category.name, 'offers': offer(p.price_now, p.stock)}
    if p.cover and not p.cover.is_sample:
        data['image'] = request.build_absolute_uri(p.cover.image.url)
    if p.rating_count:
        data['aggregateRating'] = {'@type': 'AggregateRating', 'ratingValue': round(p.rating, 1), 'reviewCount': p.rating_count}
    return script(data)


def trek(request, t):
    data = {'@type': 'TouristTrip', 'name': t.name, 'description': t.summary}
    if not t.is_sample:  # sample prices are not real offers
        data['offers'] = offer(t.price_npr, t.bookable)
    if t.image:
        data['image'] = request.build_absolute_uri(t.image.url)
    return script(data)

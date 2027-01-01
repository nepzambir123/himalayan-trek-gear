from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from shop.models import Product
from treks.models import Destination, TrekPackage
from website.models import Post


class Pages(Sitemap):
    def items(self):
        return ['home', 'treks', 'destinations', 'calculator', 'shop', 'gallery', 'about', 'blog', 'contact', 'faqs']

    def location(self, item):
        return reverse(item)


class Rows(Sitemap):
    """One address for each row. `rows` is a function, so the list is fresh every time."""
    def __init__(self, rows, page, field='pk'):
        self.rows, self.page, self.field = rows, page, field

    def items(self):
        return self.rows().order_by('pk')

    def location(self, item):
        return reverse(self.page, args=[getattr(item, self.field)])


SITEMAPS = {
    'pages': Pages,
    'treks': Rows(lambda: TrekPackage.objects.filter(active=True), 'trek'),
    'destinations': Rows(lambda: Destination.objects.filter(active=True), 'destination', 'slug'),
    'products': Rows(lambda: Product.objects.filter(active=True), 'product'),
    'posts': Rows(Post.live, 'post', 'slug'),
}

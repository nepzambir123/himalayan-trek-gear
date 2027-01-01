from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from PIL import Image

from .models import Category, Product, ShopInfo
from .templatetags.money import npr


class HomeTests(TestCase):
    def setUp(self):
        call_command('seed_demo', verbosity=0)

    def test_home_uses_saved_prices_and_hides_inactive(self):
        Product.objects.filter(name='Trail 45L Backpack').update(price_npr=125000)
        Product.objects.filter(name='Two-Person Camp Tent').update(active=False)
        page = self.client.get('/')
        self.assertContains(page, 'NPR 1,25,000')
        self.assertContains(page, 'Out of stock')
        self.assertNotContains(page, 'Two-Person Camp Tent')

    def test_seed_keeps_admin_edits(self):
        Product.objects.filter(name='Trail 45L Backpack').update(price_npr=1)
        call_command('seed_demo', verbosity=0)
        self.assertEqual(Product.objects.get(name='Trail 45L Backpack').price_npr, 1)

    def test_example_photo_is_labelled_and_credited(self):
        p = Product.objects.get(name='Trail 45L Backpack')
        self.assertNotContains(self.client.get('/shop/'), 'example photo')
        p.images.create(image='products/x.jpg', description='A pack', is_sample=True,
                        credit='Maya, CC BY 4.0', source='https://example.com/photo')
        self.assertContains(self.client.get('/shop/'), 'example photo', count=1)
        page = self.client.get(f'/product/{p.pk}/')
        self.assertContains(page, 'Example photo.')
        self.assertContains(page, '<a class="text-link" href="https://example.com/photo">Maya, CC BY 4.0</a>', html=True)

    def test_npr(self):
        self.assertEqual([npr(n) for n in (450, 1500, 125000)], ['NPR 450', 'NPR 1,500', 'NPR 1,25,000'])

    def test_dollar_prices_follow_the_admin_rate(self):
        ShopInfo.objects.update(usd_rate=150)
        Product.objects.filter(name='Trail 45L Backpack').update(price_npr=7520)  # $50.13, shown as $50
        self.assertContains(self.client.get('/shop/'), '$50 <span class="rupees">NPR 7,520</span>')
        found = self.client.get('/shop/?min_price=50&max_price=50').context['products']
        self.assertIn('Trail 45L Backpack', [p.name for p in found])
        self.assertNotIn('Two-Person Camp Tent', [p.name for p in found])
        ShopInfo.objects.all().delete()
        self.assertEqual(self.client.get('/shop/').status_code, 200)

    def test_contact_details_come_from_admin(self):
        self.assertContains(self.client.get('/'), 'sample contact details')
        ShopInfo.objects.update(phone='01-5550000', is_sample=False)
        page = self.client.get('/')
        self.assertContains(page, '01-5550000')
        self.assertNotContains(page, 'sample contact details')


class ShopTests(TestCase):
    def setUp(self):
        call_command('seed_demo', verbosity=0)

    def names(self, **query):
        return [p.name for p in self.client.get('/shop/', query).context['products']]

    def test_search_filter_and_sort(self):
        self.assertEqual(self.names(q='tent'), ['Two-Person Camp Tent'])
        tents = Category.objects.get(name='Camping Tents').pk
        self.assertEqual(self.names(category=tents), ['Two-Person Camp Tent'])
        self.assertEqual(self.names(min_price=17, max_price=21, sort='price-low'),
                         ['Folding Trekking Poles', 'Quick-Dry Hiking Pants'])
        self.assertEqual(self.names(sort='price-high')[0], 'Two-Person Camp Tent')

    def test_bad_filters_do_not_crash(self):
        page = self.client.get('/shop/', {'category': 'x', 'min_price': '-5', 'sort': 'bad', 'page': 'z'})
        self.assertEqual(page.status_code, 200)
        self.assertEqual(self.names(max_price=0), [])

    def test_pages_keep_filters(self):
        cat = Category.objects.get(name='Camping Tents')
        for n in range(13):
            Product.objects.create(category=cat, name=f'T{n}', description='x', price_npr=5)
        self.assertContains(self.client.get('/shop/', {'max_price': 5}), 'max_price=5&amp;page=2')

    def test_product_page_and_hidden_product(self):
        p = Product.objects.first()
        p.sizes = '40, 41,'
        p.save()
        page = self.client.get(f'/product/{p.pk}/')
        self.assertContains(page, '<option value="40">40</option>', html=True)
        self.assertContains(page, '<option value="41">41</option>', html=True)
        Product.objects.update(active=False)
        self.assertEqual(self.client.get(f'/product/{p.pk}/').status_code, 404)


class UploadTests(TestCase):
    def upload(self, name, data):
        call_command('seed_demo', verbosity=0)
        self.client.force_login(User.objects.create_superuser('boss'))
        p = Product.objects.first()
        return p, self.client.post(f'/admin/shop/product/{p.pk}/change/', {
            'category': p.category_id, 'name': p.name, 'description': p.description,
            'price_npr': 900, 'discount_percent': 0, 'stock': 1, 'active': 'on',
            'images-TOTAL_FORMS': 1, 'images-INITIAL_FORMS': 0,
            'images-0-image': SimpleUploadedFile(name, data), 'images-0-description': 'Side view'})

    def test_admin_photo_upload(self):
        buffer = BytesIO()
        Image.new('RGB', (40, 30)).save(buffer, 'PNG')
        with TemporaryDirectory() as folder, self.settings(MEDIA_ROOT=folder):
            p, reply = self.upload('boot.png', buffer.getvalue())
            self.assertEqual(reply.status_code, 302)
            self.assertContains(self.client.get(f'/product/{p.pk}/'), 'alt="Side view"')

    def test_fake_photo_is_refused(self):
        p, reply = self.upload('fake.png', b'<script>')
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(p.images.count(), 0)

from django.contrib.auth.models import Permission, User
from django.test import TestCase

from .models import Category, Order, Product


class DashboardTests(TestCase):
    def setUp(self):
        buyer = User.objects.create_user('buyer')
        self.order = Order.objects.create(user=buyer, name='Pasang', phone='98', address='Thamel', delivery_area='Kathmandu',
                                          delivery_fee_npr=150, total_npr=125000)
        Product.objects.create(category=Category.objects.create(name='Tarps'), name='Tarp', description='Tarp', price_npr=900, stock=2)

    def test_shows_what_needs_doing(self):
        self.client.force_login(User.objects.create_superuser('boss'))
        page = self.client.get('/admin/')
        self.assertContains(page, 'Pasang')
        self.assertContains(page, 'NPR 1,25,000')
        for card in page.context['board']['cards']:
            self.assertEqual(self.client.get(card['url']).context['cl'].result_count, card['count'], card['label'])

    def test_staff_see_only_what_they_may_open(self):
        staff = User.objects.create_user('helper', is_staff=True)
        staff.user_permissions.add(Permission.objects.get(codename='view_product'))
        self.client.force_login(staff)
        page = self.client.get('/admin/')
        self.assertContains(page, 'Low stock')
        self.assertNotContains(page, 'Pasang')
        self.assertNotContains(page, 'New orders')

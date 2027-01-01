from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, override_settings

from .models import DeliveryArea, Order, Product


@override_settings(KHALTI_SECRET_KEY='')
class OrderTests(TestCase):
    def setUp(self):
        call_command('seed_demo', verbosity=0)
        self.user = User.objects.create(username='maya')
        self.client.force_login(self.user)
        self.p = Product.objects.get(name='Two-Person Camp Tent')  # NPR 16,500, 4 in stock

    def add(self, **data):
        return self.client.post(f'/cart/add/{self.p.pk}/', {'quantity': 1, **data}, follow=True)

    def order(self, area='Inside Kathmandu Valley', prices=None, **data):
        prices = prices or self.client.get('/checkout/').context['prices']
        return self.client.post('/checkout/', {
            'name': 'Maya', 'phone': '9800000000', 'address': 'Patan', 'prices': prices,
            'area': DeliveryArea.objects.get(name=area).pk, **data}, follow=True)

    def stock(self):
        self.p.refresh_from_db()
        return self.p.stock

    def test_totals_use_the_two_delivery_fees(self):
        for area, total in (('Inside Kathmandu Valley', 33150), ('Outside Kathmandu Valley', 33200)):
            self.add(quantity=2)
            self.order(area)
            self.assertEqual(Order.objects.first().total_npr, total)
        self.assertEqual(self.stock(), 0)
        self.assertEqual(self.client.session['cart'], {})

    def test_cart_limits_update_and_remove(self):
        self.add(quantity=3)
        self.assertContains(self.add(quantity=2), 'Only 4 of')
        key = next(iter(self.client.session['cart']))
        for wanted, saved in (('4', 4), ('5', 4), ('0', 4), ('-1', 4), ('x', 4)):
            self.client.post('/cart/update/', {'key': key, 'quantity': wanted})
            self.assertEqual(self.client.session['cart'][key], saved)
        self.client.post('/cart/update/', {'key': key, 'remove': 1})
        self.assertEqual(self.client.session['cart'], {})

    def test_size_must_be_offered(self):
        Product.objects.filter(pk=self.p.pk).update(sizes='S, M')
        self.add(size='XXL')
        self.add()
        self.assertFalse(self.client.session.get('cart'))
        self.add(size='M')
        self.order()
        self.assertEqual(Order.objects.get().items.get().size, 'M')

    def test_changed_price_must_be_seen_first(self):
        self.add()
        prices = self.client.get('/checkout/').context['prices']
        Product.objects.filter(pk=self.p.pk).update(price_npr=20000)
        self.assertContains(self.order(prices=prices), 'price has changed')
        self.assertEqual(Order.objects.count(), 0)

    def test_sold_out_order_saves_nothing(self):
        self.add(quantity=2)
        Product.objects.filter(pk=self.p.pk).update(stock=1)
        self.assertContains(self.order(), 'not enough')
        self.assertEqual((Order.objects.count(), self.stock()), (0, 1))

    def test_same_checkout_sent_twice_makes_one_order(self):
        self.add()
        self.client.get('/checkout/')
        before = dict(self.client.session)
        self.order()
        session = self.client.session
        session.update(before)
        session.save()
        self.order()
        self.assertEqual((Order.objects.count(), self.stock()), (1, 3))

    def test_bad_phone_is_refused(self):
        self.add()
        self.assertContains(self.order(phone='123'), '10-digit')
        self.assertEqual(Order.objects.count(), 0)

    def test_orders_are_private(self):
        self.add()
        self.order()
        url = f'/orders/{Order.objects.get().pk}/'
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.force_login(User.objects.create(username='other'))
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_admin_cancel_returns_stock_once(self):
        self.add(quantity=2)
        self.order()
        o = Order.objects.get()
        self.client.force_login(User.objects.create_superuser('boss'))
        form = {'name': 'Maya', 'phone': '9800000000', 'address': 'Patan', 'status': 'cancelled',
                'items-TOTAL_FORMS': 1, 'items-INITIAL_FORMS': 1, 'items-0-id': o.items.get().pk, 'items-0-order': o.pk,
                'payments-TOTAL_FORMS': 0, 'payments-INITIAL_FORMS': 0}
        for _ in range(2):
            self.assertEqual(self.client.post(f'/admin/shop/order/{o.pk}/change/', form).status_code, 302)
        o.refresh_from_db()
        self.assertEqual((o.status, self.stock()), ('cancelled', 4))


class AccountTests(TestCase):
    def test_guest_cart_survives_signup_and_returns_to_checkout(self):
        call_command('seed_demo', verbosity=0)
        self.client.post(f"/cart/add/{Product.objects.get(name='Compact Camp Stove').pk}/", {'quantity': 1})
        self.assertRedirects(self.client.get('/checkout/'), '/account/login/?next=/checkout/')
        form = {'username': 'sita', 'email': 's@example.com', 'password1': 'Trail-9917', 'password2': 'Trail-9917'}
        self.assertRedirects(self.client.post('/account/signup/', {**form, 'next': '/checkout/'}), '/checkout/')
        self.client.post('/account/logout/')
        self.assertTrue(self.client.login(username='sita', password='Trail-9917'))

    def test_signup_ignores_outside_links(self):
        form = {'username': 'sita', 'email': 's@example.com', 'password1': 'Trail-9917', 'password2': 'Trail-9917'}
        self.assertRedirects(self.client.post('/account/signup/', {**form, 'next': 'https://evil.example/'}), '/account/')

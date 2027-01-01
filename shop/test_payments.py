import base64
import hashlib
import hmac
import io
import json
from datetime import timedelta
from unittest.mock import patch
from urllib.error import URLError

from django.contrib.auth.models import Permission, User
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from .models import Coupon, DeliveryArea, Offer, Order, Payment, Product


class Shopping(TestCase):
    def setUp(self):
        call_command('seed_demo', verbosity=0)
        self.maya = User.objects.create(username='maya')
        self.boss = User.objects.create_superuser('boss')
        self.client.force_login(self.maya)
        self.tent = Product.objects.get(name='Two-Person Camp Tent')  # NPR 16,500, 4 in stock

    def buy(self, coupon=None, **data):
        self.client.post(f'/cart/add/{self.tent.pk}/', {'quantity': 1})
        if coupon:
            self.client.post('/cart/coupon/', {'code': coupon})
        prices = self.client.get('/checkout/').context['prices']
        self.reply = self.client.post('/checkout/', {'name': 'Maya', 'phone': '9800000000', 'address': 'Patan', 'prices': prices,
                                                     'area': DeliveryArea.objects.get(name='Inside Kathmandu Valley').pk, **data})
        return Order.objects.first()

    def pay(self, **data):
        self.client.force_login(self.boss)
        return self.client.post('/admin/shop/payment/add/', {'kind': 'payment', 'method': 'cash', 'status': 'verified', **data})


@override_settings(KHALTI_SECRET_KEY='', ESEWA_SECRET_KEY='')
class DiscountTests(Shopping):
    def test_bigger_discount_wins_and_is_charged(self):
        today = timezone.localdate()
        Product.objects.filter(pk=self.tent.pk).update(discount_percent=10)
        offer = Offer.objects.create(title='Autumn', discount_percent=20, starts=today, ends=today)
        offer.products.add(self.tent)
        page = self.client.get(f'/product/{self.tent.pk}/')
        self.assertContains(page, 'NPR 13,200')
        self.assertContains(page, '20% off')
        self.assertEqual(self.buy().total_npr, 13200 + 150)
        self.assertEqual(Order.objects.get().items.get().unit_price_npr, 13200)
        Offer.objects.update(ends=today - timedelta(days=1), starts=today - timedelta(days=5))
        self.assertEqual(Product.objects.get(pk=self.tent.pk).price_now, 14850)

    def test_filters_and_sorting_use_the_discounted_price(self):
        Product.objects.filter(pk=self.tent.pk).update(discount_percent=90)  # NPR 1,650, about $11
        found = [p.name for p in self.client.get('/shop/', {'max_price': 12}).context['products']]
        self.assertEqual(found, ['Two-Person Camp Tent'])
        self.assertEqual(self.client.get('/shop/', {'sort': 'price-low'}).context['products'][0].name, 'Two-Person Camp Tent')

    def test_coupon_is_taken_off_and_counted(self):
        Coupon.objects.create(code='TREK10', value=10, max_uses=1)
        order = self.buy('trek10')
        self.assertEqual((order.discount_npr, order.total_npr), (1650, 16500 - 1650 + 150))
        self.assertNotIn('coupon', self.client.session)
        self.assertEqual(self.buy('TREK10').discount_npr, 0)
        self.assertContains(self.client.get(f'/orders/{order.pk}/'), 'Coupon discount')

    def test_coupon_rules(self):
        today = timezone.localdate()
        c = Coupon(code='X', kind='amount', value=99999, starts=today)
        self.assertEqual((c.discount_for(500), Coupon(code='X', value=10, starts=today, min_order_npr=600, pk=1).problem(500)[:17]), (500, 'This coupon needs'))
        self.assertTrue(Coupon(code='X', value=1, starts=today + timedelta(days=1)).problem(1))
        self.assertTrue(Coupon(code='X', value=1, starts=today, ends=today - timedelta(days=1)).problem(1))
        self.assertTrue(Coupon(code='X', value=1, starts=today, active=False).problem(1))

    def test_coupon_that_ends_during_checkout_saves_nothing(self):
        Coupon.objects.create(code='LAST', value=10)
        with patch('shop.views.cart_coupon', return_value=(Coupon.objects.get(), 1650, '')):
            Coupon.objects.update(active=False)
            self.buy()
        self.assertRedirects(self.reply, '/cart/')
        self.tent.refresh_from_db()
        self.assertEqual((Order.objects.count(), self.tent.stock), (0, 4))


@override_settings(KHALTI_SECRET_KEY='', ESEWA_SECRET_KEY='')
class PaymentTests(Shopping):
    def test_part_payment_then_the_rest_then_refund(self):
        order = self.buy()
        for amount, status in ((6650, 'unpaid'), (10000, 'paid')):
            self.assertEqual(self.pay(order=order.pk, amount_npr=amount).status_code, 302)
            order.refresh_from_db()
            self.assertEqual(order.payment_status, status)
        self.assertContains(self.pay(order=order.pk, amount_npr=1), 'still to pay')
        self.assertContains(self.pay(order=order.pk, kind='refund', amount_npr=16651), 'cannot refund more')
        for amount, status in ((650, 'paid'), (16000, 'refunded')):
            self.assertEqual(self.pay(order=order.pk, kind='refund', amount_npr=amount).status_code, 302)
            order.refresh_from_db()
            self.assertEqual(order.payment_status, status)
        self.assertFalse(order.can_pay)

    def test_bank_payment_waits_until_verified(self):
        order = self.buy()
        self.assertContains(self.pay(order=order.pk, method='bank', amount_npr=16650, status='pending'), 'Enter the transaction ID')
        for reference in ('B1', 'B2'):
            self.pay(order=order.pk, method='bank', amount_npr=16650, status='pending', reference=reference)
        self.assertContains(self.pay(order=order.pk, method='bank', amount_npr=5, reference='B1'), 'already recorded')
        order.refresh_from_db()
        self.assertEqual(order.payment_status, 'unpaid')
        ids = list(Payment.objects.values_list('pk', flat=True))
        self.assertEqual(len(ids), 2)
        self.client.post('/admin/shop/payment/', {'action': 'verify', '_selected_action': ids})
        order.refresh_from_db()
        self.assertEqual((order.payment_status, order.paid_npr), ('paid', 16650))  # the second one is refused
        self.client.post('/admin/shop/payment/', {'action': 'reject', '_selected_action': ids})
        self.assertEqual(sorted(Payment.objects.values_list('status', flat=True)), ['rejected', 'verified'])

    def test_saved_payment_cannot_be_changed_or_deleted(self):
        order = self.buy()
        self.pay(order=order.pk, amount_npr=100)
        url = f'/admin/shop/payment/{Payment.objects.get().pk}/'
        self.assertEqual(self.client.get(url + 'change/').status_code, 200)
        self.assertEqual(self.client.post(url + 'change/', {'amount_npr': 1}).status_code, 403)
        self.assertEqual(self.client.post(url + 'delete/', {'post': 'yes'}).status_code, 403)

    def test_someone_who_may_only_add_cannot_verify(self):
        order = self.buy()
        helper = User.objects.create(username='helper', is_staff=True)
        helper.user_permissions.set(Permission.objects.filter(codename__in=['add_payment', 'view_payment', 'view_order', 'view_booking']))
        self.client.force_login(helper)
        data = {'order': order.pk, 'kind': 'payment', 'method': 'cash', 'amount_npr': 100}
        self.assertEqual(self.client.post('/admin/shop/payment/add/', {**data, 'status': 'verified'}).status_code, 200)
        self.assertEqual(self.client.post('/admin/shop/payment/add/', {**data, 'status': 'pending'}).status_code, 302)
        self.client.post('/admin/shop/payment/', {'action': 'verify', '_selected_action': Payment.objects.get().pk})
        self.assertEqual(Payment.objects.get().status, 'pending')

    def test_cash_on_delivery_is_received_once(self):
        order = self.buy()
        self.client.force_login(self.boss)
        for _ in range(2):
            self.client.post('/admin/shop/order/', {'action': 'cash_received', '_selected_action': order.pk})
        order.refresh_from_db()
        self.assertEqual((order.status, order.payment_status, Payment.objects.count()), ('delivered', 'paid', 1))

    def test_invoice_adds_up(self):
        Coupon.objects.create(code='TREK10', value=10)
        order = self.buy('TREK10')
        self.assertEqual(self.client.get(f'/admin/shop/order/{order.pk}/invoice/').status_code, 302)
        self.pay(order=order.pk, amount_npr=5000)
        page = self.client.get(f'/admin/shop/order/{order.pk}/invoice/')
        for text in (f'OR-{order.pk:05}', 'Coupon TREK10', '-NPR 1,650', 'NPR 15,000', '-NPR 5,000', 'NPR 10,000'):
            self.assertContains(page, text)


@override_settings(KHALTI_SECRET_KEY='', ESEWA_SECRET_KEY='test-key')
class EsewaTests(Shopping):
    """No real eSewa server is used here."""
    def setUp(self):
        super().setUp()
        fake = patch('shop.esewa.urlopen')
        self.net = fake.start()
        self.addCleanup(fake.stop)
        self.order = self.buy(payment='esewa')
        self.uuid = self.order.esewa_uuid

    def come_back(self, **changes):
        body = {'product_code': 'EPAYTEST', 'transaction_uuid': self.uuid, 'total_amount': 16650.0, 'status': 'COMPLETE', 'ref_id': 'R1', **changes}
        self.net.side_effect = lambda *a, **k: io.BytesIO(json.dumps(body).encode())
        self.client.get(f'/payments/esewa/{self.order.pk}/?data=anything')
        self.order.refresh_from_db()
        return self.order.payment_status

    def test_form_is_signed(self):
        fields = self.reply.context['fields']
        text = f'total_amount=16650,transaction_uuid={self.uuid},product_code=EPAYTEST'
        right = base64.b64encode(hmac.new(b'test-key', text.encode(), hashlib.sha256).digest()).decode()
        self.assertEqual(fields['signature'], right)
        self.assertContains(self.reply, 'name="total_amount" value="16650"')
        self.assertContains(self.reply, 'https://rc-epay.esewa.com.np/api/epay/main/v2/form')

    def test_only_a_matching_answer_from_esewa_counts(self):
        self.assertEqual(self.come_back(status='PENDING', ref_id=None), 'unpaid')
        for bad in ({'total_amount': 1}, {'transaction_uuid': 'x'}, {'product_code': 'x'}, {'ref_id': None}, {'status': 'AMBIGUOUS'}):
            Order.objects.update(payment_status='unpaid')
            self.assertEqual(self.come_back(**bad), 'review', bad)
        self.assertEqual(Payment.objects.count(), 0)
        for _ in range(2):
            self.assertEqual(self.come_back(), 'paid')
        self.assertEqual(Payment.objects.get().reference, 'R1')

    def test_try_again_after_cancelling(self):
        self.come_back(status='CANCELED')
        page = self.client.post(f'/orders/{self.order.pk}/pay/')
        self.assertNotEqual(page.context['fields']['transaction_uuid'], self.uuid)
        self.net.side_effect = URLError('down')
        self.assertRedirects(self.client.post(f'/orders/{self.order.pk}/pay/'), f'/orders/{self.order.pk}/')

    def test_other_people_cannot_check_it(self):
        self.client.force_login(User.objects.create(username='other'))
        self.assertEqual(self.client.get(f'/payments/esewa/{self.order.pk}/').status_code, 404)

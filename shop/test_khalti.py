import io
import json
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, override_settings

from .models import DeliveryArea, Order, Product

PAGE = 'https://test-pay.khalti.com/?pidx=P1'


def reply(**body):
    return io.BytesIO(json.dumps(body).encode())


@override_settings(KHALTI_SECRET_KEY='test-key')
class KhaltiTests(TestCase):
    def setUp(self):
        call_command('seed_demo', verbosity=0)
        self.client.force_login(User.objects.create(username='maya'))
        fake = patch('shop.khalti.urlopen')
        self.net = fake.start()
        self.addCleanup(fake.stop)

    def order(self, *replies):
        """Buy one tent inside the valley: NPR 16,650."""
        self.net.side_effect = replies or [reply(pidx='P1', payment_url=PAGE)]
        self.client.post(f"/cart/add/{Product.objects.get(name='Two-Person Camp Tent').pk}/", {'quantity': 1})
        prices = self.client.get('/checkout/').context['prices']
        result = self.client.post('/checkout/', {'name': 'Maya', 'phone': '9800000000', 'address': 'Patan',
                                                 'area': DeliveryArea.objects.get(name='Inside Kathmandu Valley').pk, 'payment': 'khalti', 'prices': prices})
        return Order.objects.get(), result

    def come_back(self, order, *replies, query='?pidx=P1&status=Completed'):
        self.net.side_effect = replies
        page = self.client.get('/payments/khalti/' + query)
        order.refresh_from_db()
        return page

    def lookup(self, **changes):
        return reply(**{'pidx': 'P1', 'status': 'Completed', 'total_amount': 1665000, 'transaction_id': 'T1',
                        'refunded': False, **changes})

    def test_checkout_sends_paisa_and_opens_khalti(self):
        order, result = self.order()
        self.assertRedirects(result, PAGE, fetch_redirect_response=False)
        request = self.net.call_args.args[0]
        self.assertEqual(request.full_url, 'https://dev.khalti.com/api/v2/epayment/initiate/')
        self.assertEqual(request.get_header('Authorization'), 'Key test-key')
        self.assertEqual(json.loads(request.data)['amount'], 1665000)
        self.assertEqual(order.payment_status, 'unpaid')

    def test_paid_only_when_khalti_confirms(self):
        order, _ = self.order()
        self.come_back(order, self.lookup(status='Pending', transaction_id=None))
        self.assertEqual(order.payment_status, 'unpaid')
        self.come_back(order, self.lookup())
        self.assertEqual((order.payment_status, order.transaction_id), ('paid', 'T1'))
        self.come_back(order, self.lookup(status='Refunded'))
        self.assertEqual(order.payment_status, 'paid')

    def test_wrong_amount_or_unknown_status_needs_checking(self):
        order, _ = self.order()
        for bad in ({'total_amount': 1000}, {'pidx': 'P2'}, {'refunded': True}, {'status': 'Strange'}):
            Order.objects.update(payment_status='unpaid')
            self.come_back(order, self.lookup(**bad))
            self.assertEqual(order.payment_status, 'review', bad)

    def test_cancelled_payment_can_be_tried_again(self):
        order, _ = self.order()
        cancelled = HTTPError('u', 400, 'x', {}, self.lookup(status='User canceled', transaction_id=None))
        self.net.side_effect = [cancelled, reply(pidx='P9', payment_url=PAGE)]
        self.assertEqual(self.client.post(f'/orders/{order.pk}/pay/').url, PAGE)
        order.refresh_from_db()
        self.assertEqual(order.pidx, 'P9')

    def test_open_payment_is_reused_and_pending_is_not_repeated(self):
        order, _ = self.order()
        self.net.side_effect = [self.lookup(status='Initiated')]
        self.assertEqual(self.client.post(f'/orders/{order.pk}/pay/').url, PAGE)
        self.net.side_effect = [self.lookup(status='Pending')]
        self.assertEqual(self.client.post(f'/orders/{order.pk}/pay/').url, f'/orders/{order.pk}/')

    def test_khalti_down_or_bad_key_keeps_the_order(self):
        order, result = self.order(URLError('down'))
        self.assertRedirects(result, f'/orders/{order.pk}/')
        for bad in (HTTPError('u', 401, 'x', {}, reply(detail='Invalid token.')), io.BytesIO(b'<html>'),
                    reply(pidx='P1', payment_url='https://evil.example/')):
            self.net.side_effect = [bad]
            self.assertEqual(self.client.post(f'/orders/{order.pk}/pay/').url, f'/orders/{order.pk}/')
        order.refresh_from_db()
        self.assertEqual((order.pidx, order.payment_status), (None, 'unpaid'))

    def test_other_people_and_cancelled_orders_cannot_pay(self):
        order, _ = self.order()
        Order.objects.update(status='cancelled')
        self.net.reset_mock()
        self.client.post(f'/orders/{order.pk}/pay/')
        self.assertEqual(self.come_back(order, query='?pidx=wrong').status_code, 404)
        self.client.force_login(User.objects.create(username='other'))
        self.assertEqual(self.client.post(f'/orders/{order.pk}/pay/').status_code, 404)
        self.assertEqual(self.come_back(order).status_code, 404)
        self.net.assert_not_called()

    def test_admin_can_check_a_payment(self):
        order, _ = self.order()
        self.client.force_login(User.objects.create_superuser('boss'))
        self.net.side_effect = [self.lookup()]
        self.client.post('/admin/shop/order/', {'action': 'check_online', '_selected_action': order.pk})
        order.refresh_from_db()
        self.assertEqual(order.payment_status, 'paid')
        self.assertEqual(self.client.get(f'/admin/shop/order/{order.pk}/change/').status_code, 200)

    @override_settings(KHALTI_SECRET_KEY='')
    def test_no_key_hides_khalti(self):
        self.client.post(f"/cart/add/{Product.objects.get(name='Two-Person Camp Tent').pk}/", {'quantity': 1})
        self.assertNotContains(self.client.get('/checkout/'), 'Khalti')

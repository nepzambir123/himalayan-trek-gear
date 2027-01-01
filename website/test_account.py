"""The customer's account. The main rule: nobody sees or changes another customer's records."""
from datetime import timedelta
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from PIL import Image

from shop import payments
from shop.models import CustomerDetails, Notification, Order, Payment, ProfilePhoto, Review
from treks.models import Booking, Destination, Guide

from .models import ContactMessage
from .test_pages import SiteCase

PAGES = ['/account/', *(f'/account/{x}/' for x in ('profile', 'bookings', 'orders', 'payments', 'invoices', 'reviews', 'notifications', 'support', 'settings')), '/wishlist/']


def picture(size=(900, 600), kind='JPEG', **options):
    out = BytesIO()
    Image.new('RGB', size, 'green').save(out, kind, **options)
    return SimpleUploadedFile('me.jpg', out.getvalue())


class AccountCase(SiteCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.maya)

    def trip(self, days=30, **data):
        b = self.booking(status=data.pop('status', 'confirmed'), user=data.pop('user', None))
        Booking.objects.filter(pk=b.pk).update(date=timezone.localdate() + timedelta(days=days), **data)
        b.refresh_from_db()
        return b


class AccountPageTests(AccountCase):
    def test_every_page_needs_a_login_and_works_empty_and_full(self):
        for _ in range(2):
            for url in PAGES:
                self.assertEqual(self.client.get(url).status_code, 200, url)
            self.order(), self.order(status='new'), self.trip(), self.booking()
        self.client.post('/i18n/setlang/', {'language': 'ne', 'next': '/'})
        for url in PAGES:
            self.assertContains(self.client.get(url), 'मेरो प्रोफाइल')
        self.client.logout()
        for url in [*PAGES, '/account/photo/']:
            self.assertEqual(self.client.get(url).status_code, 302, url)

    def test_numbers_come_from_this_customer_only(self):
        self.trip(), self.trip(status='new'), self.trip(days=-60, status='completed'), self.trip(status='cancelled')
        self.order(), self.order(status='cancelled')
        self.trip(user=self.other), self.order(user=self.other)
        self.client.post(f'/wishlist/{self.tent.pk}/')
        page = self.client.get('/account/')
        self.assertEqual(page.context['numbers'], {'bookings': 4, 'upcoming': 2, 'completed': 1, 'orders': 2, 'pending': 4, 'wishes': 1})
        self.assertContains(page, 'Welcome back, Maya!')

    def test_filters(self):
        soon, done, lost = self.trip(), self.trip(days=-60, status='completed'), self.trip(status='cancelled')
        for show, wanted in (('', [lost, done, soon]), ('upcoming', [soon]), ('completed', [done]), ('cancelled', [lost]), ('nonsense', [lost, done, soon])):
            self.assertEqual(list(self.client.get('/account/bookings/', {'show': show}).context['rows']), wanted)
        new, old = self.order(status='new'), self.order()
        self.assertEqual(list(self.client.get('/account/orders/', {'show': 'open'}).context['rows']), [new])
        self.assertEqual(list(self.client.get('/account/orders/', {'show': 'delivered'}).context['rows']), [old])

    def test_more_rows_do_not_mean_more_database_queries(self):
        used = {}
        for _ in range(2):
            for _ in range(3):
                Payment.objects.create(order=self.order(), amount_npr=5)
                self.trip()
            for url in ('/account/', '/account/bookings/', '/account/orders/', '/account/payments/', '/account/invoices/'):
                with CaptureQueriesContext(connection) as queries:
                    self.client.get(url)
                self.assertEqual(used.setdefault(url, len(queries)), len(queries), url)

    def test_booking_page_shows_plan_and_guide_to_its_owner_only(self):
        guide = Guide.objects.create(name='Pasang Example', phone='9800000000', licence_number='SECRET-1')
        b = self.trip(guide=guide, staff_note='Staff only words')
        page = self.client.get(f'/bookings/{b.token}/')
        for text in ('Your trek is confirmed', 'Pasang Example', 'Itinerary', b.package.days.first().title):
            self.assertContains(page, text)
        for text in ('Staff only words', '9800000000', 'SECRET-1'):
            self.assertNotContains(page, text)
        self.client.force_login(self.other)
        self.assertTemplateNotUsed(self.client.get(f'/bookings/{b.token}/'), 'account/booking.html')
        self.assertNotContains(self.client.get('/account/bookings/'), b.package_name)

    def test_orders_of_others_are_closed(self):
        order = self.order(user=self.other)
        for url in (f'/orders/{order.pk}/', f'/orders/{order.pk}/invoice/?file=pdf'):
            self.assertEqual(self.client.get(url).status_code, 404)


class MoneyTests(AccountCase):
    def test_totals_count_verified_money_and_skip_cancelled(self):
        order = self.order(status='new')  # 16,500
        Payment.objects.create(order=order, amount_npr=1500, status='verified', verified_at=timezone.now())
        Payment.objects.create(order=order, amount_npr=900, method='esewa', reference='ES-77', note='Staff words')
        self.order(status='cancelled')
        self.trip()  # 200
        page = self.client.get('/account/payments/')
        self.assertEqual((page.context['paid_npr'], page.context['pending_npr']), (1500, 15200))
        self.assertContains(page, 'ES-77')
        self.assertNotContains(page, 'Staff words')

    def test_a_refunded_order_has_nothing_to_pay(self):
        order = self.order()
        for kind in ('payment', 'refund'):
            Payment.objects.create(order=order, kind=kind, amount_npr=16500, status='verified', verified_at=timezone.now())
        payments.sync(order)
        self.assertEqual(self.client.get('/account/payments/').context['pending_npr'], 0)

    def test_payment_addresses_and_ids_are_never_shown(self):
        order = self.order(status='new')
        Order.objects.filter(pk=order.pk).update(payment_method='khalti', pidx='PIDX-1', payment_url='https://pay.example/PIDX-1')
        for url in ('/account/', '/account/orders/', '/account/payments/', f'/orders/{order.pk}/'):
            self.assertNotContains(self.client.get(url), 'PIDX-1')

    def test_pdf_invoice(self):
        order = self.order()
        Order.objects.filter(pk=order.pk).update(name='Maya <b>& Sons')
        Payment.objects.create(order=order, amount_npr=500, status='verified', verified_at=timezone.now())
        for url in (f'/orders/{order.pk}/invoice/', f'/bookings/{self.trip().token}/invoice/'):
            reply = self.client.get(url, {'file': 'pdf'})
            self.assertEqual(reply['Content-Type'], 'application/pdf')
            self.assertTrue(reply.content.startswith(b'%PDF'))
        Order.objects.filter(pk=order.pk).update(name='माया')  # the PDF font has no Nepali, so the page to print opens
        self.assertContains(self.client.get(f'/orders/{order.pk}/invoice/', {'file': 'pdf'}), 'माया')


class ProfileTests(AccountCase):
    data = {'first_name': 'Maya', 'last_name': 'Rai', 'email': 'maya@example.com', 'phone': '9812345678', 'birth_date': '1995-04-12',
            'address': 'Patan 3', 'city': 'Lalitpur', 'country': 'Nepal', 'emergency_name': 'Asha', 'emergency_phone': '9811111111'}

    def test_details_are_saved(self):
        self.assertRedirects(self.client.post('/account/profile/', self.data), '/account/profile/')
        saved = CustomerDetails.objects.get(user=self.maya)
        self.assertEqual((saved.city, str(saved.birth_date), saved.emergency_name), ('Lalitpur', '1995-04-12', 'Asha'))
        self.assertContains(self.client.get('/account/profile/'), 'value="1995-04-12"')
        self.client.post(f'/cart/add/{self.tent.pk}/', {'quantity': 1})
        self.assertContains(self.client.get('/checkout/'), 'value="Patan 3, Lalitpur"')

    def test_bad_details_are_refused(self):
        tomorrow = timezone.localdate() + timedelta(days=1)
        for bad in ({'birth_date': tomorrow}, {'birth_date': '1800-01-01'}, {'emergency_phone': 'abc'}, {'email': 'x'}):
            self.assertEqual(self.client.post('/account/profile/', {**self.data, **bad}).status_code, 200, bad)
        self.assertFalse(CustomerDetails.objects.exists())

    def test_photo_is_private_small_and_has_no_hidden_details(self):
        exif = Image.Exif()
        exif[0x010F] = 'PhoneMaker'
        self.client.post('/account/photo/', {'photo': picture(exif=exif)})
        reply = self.client.get('/account/photo/')
        self.assertEqual(reply['Content-Type'], 'image/jpeg')
        self.assertNotIn(b'PhoneMaker', reply.content)
        self.assertEqual(Image.open(BytesIO(reply.content)).size, (320, 320))
        self.assertContains(self.client.get('/account/'), '/account/photo/?v=')
        self.client.force_login(self.other)
        self.assertEqual(self.client.get('/account/photo/').status_code, 404)
        self.client.force_login(self.maya)
        self.client.post('/account/photo/', {'remove': '1'})
        self.assertFalse(ProfilePhoto.objects.exists())

    def test_files_that_are_not_photos_are_refused(self):
        for bad in (SimpleUploadedFile('x.jpg', b'<script>'), SimpleUploadedFile('x.svg', b'<svg/>'), picture(kind='GIF'),
                    SimpleUploadedFile('big.jpg', picture().read() + b'0' * (4 * 1024 * 1024))):
            self.client.post('/account/photo/', {'photo': bad})
        self.client.post('/account/photo/')
        self.assertFalse(ProfilePhoto.objects.exists())


class WishReviewNoticeTests(AccountCase):
    def test_treks_and_destinations_can_be_saved(self):
        place = Destination.objects.first()
        for url, name in ((f'/wishlist/trek/{self.trek.pk}/', self.trek.name), (f'/wishlist/destination/{place.pk}/', place.summary)):
            self.client.post(url, {'next': '/treks/'})
            self.assertContains(self.client.get('/wishlist/'), name)
            self.client.post(url)
            page = self.client.get('/wishlist/')
            self.assertFalse([*page.context['treks'], *page.context['destinations']])
        self.client.post(f'/wishlist/trek/{self.trek.pk}/')
        self.assertContains(self.client.get(f'/treks/{self.trek.pk}/'), 'On your wishlist')
        self.assertContains(self.client.get(f'/destinations/{place.slug}/'), 'Add to wishlist')

    def test_reviews_wait_then_can_be_edited(self):
        self.order(), self.booking(), self.trip()
        page = self.client.get('/account/reviews/')
        self.assertEqual([w['thing'] for w in page.context['waiting']], [self.tent, self.trek])
        back = {'next': '/account/reviews/', 'name': 'Maya', 'rating': 4, 'text': 'Dry all night'}
        self.assertRedirects(self.client.post(f'/product/{self.tent.pk}/review/', back), '/account/reviews/')
        page = self.client.get('/account/reviews/')
        self.assertEqual([w['thing'] for w in page.context['waiting']], [self.trek])
        self.assertContains(page, 'Dry all night')
        Order.objects.all().update(status='cancelled')  # no longer a real purchase, so it can be read but not edited
        self.assertIsNone(self.client.get('/account/reviews/').context['written'][0].form)

    def test_staff_actions_tell_the_right_customer(self):
        order, trip, theirs = self.order(status='new'), self.trip(status='new'), self.order(status='new', user=self.other)
        review = Review.objects.create(user=self.maya, product=self.tent, name='Maya', rating=5, text='Good')
        staff = self.client_class()
        staff.force_login(self.boss)
        for url, action, pk in (('shop/order', 'confirm', order.pk), ('shop/order', 'cash_received', order.pk), ('shop/order', 'confirm', theirs.pk),
                                ('treks/booking', 'confirm', trip.pk), ('shop/review', 'approve', review.pk)):
            staff.post(f'/admin/{url}/', {'action': action, '_selected_action': pk})
        self.assertEqual([n.kind for n in self.maya.notifications.order_by('id')],
                         ['order_confirmed', 'payment_received', 'order_delivered', 'booking_confirmed', 'review_approved'])
        self.assertEqual(self.client.get('/account/').context['unread'], 5)
        self.assertContains(self.client.get('/account/notifications/'), 'Your trek is confirmed')
        self.assertEqual(self.client.get('/account/').context['unread'], 0)
        self.assertEqual(Notification.objects.filter(user=self.other, read=False).count(), 1)

    def test_support_message_reaches_staff(self):
        self.assertContains(self.client.get('/account/support/', {'about': 'Order 5'}), 'value="Order 5"')
        self.client.post('/account/support/', {'name': 'Maya', 'email': 'maya@example.com', 'subject': 'Order 5', 'text': 'Where is it?'})
        self.assertEqual(ContactMessage.objects.get().subject, 'Order 5')

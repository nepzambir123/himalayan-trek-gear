from datetime import timedelta

from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from shop.models import Payment

from .models import Booking, Guide, GuideLeave, TrekPackage


class BookingPortalTests(TestCase):
    def setUp(self):
        call_command('seed_treks', verbosity=0)
        self.t = TrekPackage.objects.get(name='Mardi Himal')  # 5 days
        self.day = timezone.localdate() + timedelta(days=30)
        self.guide = Guide.objects.create(name='Pemba', phone='98')
        self.client.force_login(User.objects.create_superuser('boss'))

    def booking(self, day=None, trek=None, **data):
        t = trek or self.t
        return Booking.objects.create(package=t, package_name=t.name, name='Maya', email='m@example.com', phone='98', people=2,
                                      date=day or self.day, price_npr=t.price_npr, total_npr=2 * t.price_npr, **data)

    def edit(self, b, **data):
        reply = self.client.post(f'/admin/treks/booking/{b.pk}/change/', {
            'status': b.status, 'date': b.date, 'people': b.people, 'name': b.name, 'email': b.email, 'phone': b.phone,
            'payments-TOTAL_FORMS': 0, 'payments-INITIAL_FORMS': 0, 'guide': b.guide_id or '', 'advance_npr': b.advance_npr, 'staff_note': '', **data})
        b.refresh_from_db()
        return reply

    def test_change_date_and_people_updates_the_total(self):
        b = self.booking()
        self.assertEqual(self.edit(b, people=3, date=self.day + timedelta(days=2)).status_code, 302)
        self.assertEqual((b.people, b.total_npr, b.date), (3, 3 * self.t.price_npr, self.day + timedelta(days=2)))
        for bad in ({'people': 0}, {'date': timezone.localdate() - timedelta(days=1)}, {'advance_npr': 10 ** 7}):
            self.assertEqual(self.edit(b, **bad).status_code, 200, bad)
        self.assertEqual(b.people, 3)

    def test_guide_cannot_be_in_two_places(self):
        self.edit(self.booking(), guide=self.guide.pk)
        last = self.booking(self.day + timedelta(days=4))
        self.assertContains(self.edit(last, guide=self.guide.pk), 'is leading Booking')
        same_group, after = self.booking(), self.booking(self.day + timedelta(days=5))
        for fine in (same_group, after):
            self.assertEqual(self.edit(fine, guide=self.guide.pk).status_code, 302)
        moved = self.edit(after, date=self.day + timedelta(days=1), guide=self.guide.pk)
        self.assertContains(moved, 'is leading Booking')
        self.assertEqual(after.date, self.day + timedelta(days=5))

    def test_guide_away_or_not_working(self):
        b = self.booking()
        GuideLeave.objects.create(guide=self.guide, starts=self.day + timedelta(days=4), ends=self.day + timedelta(days=9))
        self.assertContains(self.edit(b, guide=self.guide.pk), 'is away from')
        GuideLeave.objects.all().delete()
        Guide.objects.update(active=False)
        self.assertContains(self.edit(b, guide=self.guide.pk), 'is not active')

    def test_advance_remaining_and_refund_due(self):
        b = self.booking(advance_npr=20000)
        pay = lambda n, **x: self.client.post('/admin/shop/payment/add/', {  # noqa: E731
            'booking': b.pk, 'kind': 'payment', 'method': 'cash', 'amount_npr': n, 'status': 'verified', **x})
        for amount, label in ((5000, 'Part of advance paid'), (15000, 'Advance paid'), (b.total_npr - 20000, 'Fully paid')):
            self.assertEqual(pay(amount).status_code, 302)
            self.assertEqual(Booking.objects.get().payment_state[1], label)
        self.assertContains(self.client.get(f'/admin/treks/booking/{b.pk}/invoice/'), f'TB-{b.pk:05}')
        self.client.post('/admin/treks/booking/', {'action': 'cancel', '_selected_action': b.pk})
        self.assertEqual(Booking.objects.get().payment_state[1], 'Refund due')
        self.assertContains(pay(1), 'is cancelled')
        pay(b.total_npr, kind='refund')
        self.assertEqual((Booking.objects.get().paid_npr, Payment.objects.count()), (0, 4))

    def test_actions_are_logged_and_cannot_revive_a_cancelled_booking(self):
        b = self.booking(status='cancelled')
        self.client.post('/admin/treks/booking/', {'action': 'confirm', '_selected_action': b.pk})
        b.refresh_from_db()
        self.assertEqual((b.status, LogEntry.objects.count()), ('cancelled', 0))
        b = self.booking()
        for action in ('confirm', 'complete'):
            self.client.post('/admin/treks/booking/', {'action': action, '_selected_action': b.pk})
        b.refresh_from_db()
        self.assertEqual((b.status, LogEntry.objects.count()), ('completed', 2))

    def test_search_and_filter(self):
        self.booking()
        other = self.booking(status='confirmed')
        Booking.objects.filter(pk=other.pk).update(name='Tenzing')
        for query, count in (({'q': 'tenz'}, 1), ({'q': 'nobody'}, 0), ({'status__exact': 'new'}, 1), ({'package__id__exact': self.t.pk}, 2)):
            self.assertEqual(self.client.get('/admin/treks/booking/', query).context['cl'].result_count, count, query)

    def test_new_bookings_ask_for_the_advance(self):
        call_command('seed_demo', verbosity=0)
        self.client.post(f'/treks/{self.t.pk}/book/', {'name': 'Maya', 'email': 'm@example.com', 'phone': '9800000000', 'people': 2, 'date': self.day, 'pricing': 'person',
                                                       'token': '6f1f5c1e-9d0b-4a4e-8a52-0f6c3f8f3a11', 'price': self.t.price_npr})
        b = Booking.objects.get()
        self.assertEqual(b.advance_npr, b.total_npr * 30 // 100)
        self.assertContains(self.client.get(f'/bookings/{b.token}/'), 'Advance to pay')

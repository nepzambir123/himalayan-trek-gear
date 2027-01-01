import uuid
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from .models import Booking, TrekPackage


class TrekTests(TestCase):
    def setUp(self):
        call_command('seed_treks', verbosity=0)
        self.t = TrekPackage.objects.get(name='Mardi Himal')
        self.url = f'/treks/{self.t.pk}/book/'

    def book(self, **data):
        return self.client.post(self.url, {
            'name': 'Maya', 'email': 'm@example.com', 'phone': '+977 9800000000', 'people': 3,
            'date': timezone.localdate() + timedelta(days=30), 'token': uuid.uuid4(), 'pricing': 'person', 'price': self.t.price_npr, **data}, follow=True)

    def test_all_eight_treks_have_working_pages(self):
        self.assertEqual(len(self.client.get('/treks/').context['treks']), 8)
        for t in TrekPackage.objects.all():
            self.assertEqual(t.days.count(), t.duration_days)
            self.assertContains(self.client.get(f'/treks/{t.pk}/'), f'Day {t.duration_days}:')
            self.assertEqual(self.client.get(f'/treks/{t.pk}/book/').status_code, 200)

    def test_photo_shows_with_its_credit(self):
        url = f'/treks/{self.t.pk}/'
        self.assertNotContains(self.client.get(url), 'Photo:')
        TrekPackage.objects.filter(pk=self.t.pk).update(
            image='treks/x.jpg', image_credit='Maya, CC BY 4.0', image_source='https://example.com/photo')
        page = self.client.get(url)
        self.assertContains(page, '/media/treks/x.jpg')
        self.assertContains(page, '<a class="text-link" href="https://example.com/photo">Maya, CC BY 4.0</a>', html=True)

    def test_total_uses_saved_price_not_the_browser(self):
        TrekPackage.objects.filter(pk=self.t.pk).update(price_npr=40000)
        self.assertContains(self.book(), 'price has changed')
        self.assertContains(self.book(price=1), 'price has changed')
        self.assertEqual(Booking.objects.count(), 0)
        self.assertContains(self.book(price=40000, total_npr=5), 'NPR 1,20,000')
        self.assertEqual(Booking.objects.get().total_npr, 120000)

    def test_bad_details_are_refused(self):
        today = timezone.localdate()
        for bad in ({'people': 0}, {'people': 21}, {'date': today}, {'date': today + timedelta(days=800)},
                    {'email': 'x'}, {'phone': 'abc'}, {'token': 'x'}):
            self.assertEqual(self.book(**bad).status_code, 200)
        self.assertEqual(Booking.objects.count(), 0)

    def test_form_sent_twice_makes_one_booking(self):
        token = uuid.uuid4()
        self.book(token=token)
        self.assertContains(self.book(token=token), 'already have')
        self.assertEqual(Booking.objects.count(), 1)

    def test_hidden_trek_cannot_be_booked(self):
        TrekPackage.objects.filter(pk=self.t.pk).update(active=False)
        self.assertEqual(self.book().status_code, 404)

    def test_booking_shows_in_the_right_account(self):
        self.client.force_login(User.objects.create(username='maya'))
        self.book()
        self.assertContains(self.client.get('/account/'), 'Mardi Himal')
        self.client.force_login(User.objects.create(username='other'))
        self.assertNotContains(self.client.get('/account/'), 'Mardi Himal')
        self.assertEqual(self.client.get(f'/bookings/{uuid.uuid4()}/').status_code, 404)

    def test_admin_confirms_and_cancels(self):
        self.book()
        b = Booking.objects.get()
        self.client.force_login(User.objects.create_superuser('boss'))
        self.assertEqual(self.client.get(f'/admin/treks/booking/{b.pk}/change/').status_code, 200)
        self.assertEqual(self.client.get(f'/admin/treks/trekpackage/{self.t.pk}/change/').status_code, 200)
        for action, status in (('confirm', 'confirmed'), ('cancel', 'cancelled')):
            self.client.post('/admin/treks/booking/', {'action': action, '_selected_action': b.pk})
            b.refresh_from_db()
            self.assertEqual(b.status, status)

    def test_seed_keeps_admin_edits(self):
        TrekPackage.objects.filter(pk=self.t.pk).update(price_npr=1)
        call_command('seed_treks', verbosity=0)
        self.t.refresh_from_db()
        self.assertEqual((self.t.price_npr, self.t.days.count()), (1, 5))

import importlib
import uuid
from datetime import timedelta
from unittest.mock import patch

from django.apps import apps
from django.contrib.auth.models import Group, User
from django.core import mail
from django.core.management import call_command
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from .models import Booking, Closure, Facility, TrekPackage


class PackageCase(TestCase):
    def setUp(self):
        call_command('seed_treks', verbosity=0)
        self.t = TrekPackage.objects.get(name='Mardi Himal')
        self.set(price_npr=38000, group_price_npr=300000, group_size=10, group_min=4, group_max=12)
        self.day = timezone.localdate() + timedelta(days=30)

    def set(self, **changes):
        TrekPackage.objects.filter(pk=self.t.pk).update(**changes)
        self.t.refresh_from_db()

    def book(self, **data):
        return self.client.post(f'/treks/{self.t.pk}/book/', {
            'trek': self.t.pk, 'name': 'Maya', 'email': 'm@example.com', 'phone': '9800000000', 'people': 6, 'date': self.day, 'pricing': 'group',
            'token': uuid.uuid4(), 'price': self.t.price_npr, 'group_price': self.t.group_price_npr or '', **data}, follow=True)

    def refused(self, text, **data):
        before = Booking.objects.count()
        self.assertContains(self.book(**data), text)
        self.assertEqual(Booking.objects.count(), before)


class PricingTests(PackageCase):
    def test_both_ways_to_pay(self):
        for pricing, people, price, total in (('person', 1, 38000, 38000), ('person', 6, 38000, 228000), ('group', 4, 300000, 300000), ('group', 12, 300000, 300000)):
            self.book(pricing=pricing, people=people)
            b = Booking.objects.first()
            self.assertEqual((b.pricing, b.people, b.price_npr, b.total_npr), (pricing, people, price, total))

    def test_group_limits(self):
        for people in (1, 3, 13, 51, 0, ''):
            self.assertEqual(self.book(people=people).status_code, 200)
        self.refused('The group package is for 4 to 12 people.', people=3)
        self.set(max_people=8)
        self.refused('Per-person bookings are for 1 to 8 people.', pricing='person', people=9)
        self.assertEqual(Booking.objects.count(), 0)

    def test_no_group_price_means_no_group_booking(self):
        self.set(group_price_npr=None)
        self.refused('Select a valid choice', pricing='group')
        self.assertNotContains(self.client.get(f'/treks/{self.t.pk}/'), 'Group package')
        self.assertNotContains(self.client.get(f'/treks/{self.t.pk}/book/?pricing=group'), 'Group package')

    def test_browser_cannot_set_the_price(self):
        self.refused('price has changed', group_price=1)
        self.refused('Select a valid choice', pricing='free')
        self.book(total_npr=1, price_npr=1, advance_npr=1, status='confirmed')
        b = Booking.objects.get()
        self.assertEqual((b.total_npr, b.status), (300000, 'new'))

    def test_new_prices_show_everywhere_but_old_bookings_keep_theirs(self):
        self.book()
        self.set(group_price_npr=345678, price_npr=41234)
        for url in ('/treks/', f'/treks/{self.t.pk}/', f'/treks/{self.t.pk}/book/'):
            page = self.client.get(url)
            self.assertContains(page, 'NPR 3,45,678')
            self.assertContains(page, 'NPR 41,234')
        self.assertEqual(Booking.objects.get().total_npr, 300000)


class AvailabilityTests(PackageCase):
    def test_places_run_out_and_come_back(self):
        self.set(places_per_date=10)
        self.book(people=6)
        self.refused('Only 4 places are left', people=5)
        self.book(people=4)
        self.refused('This date is full', people=1, pricing='person')
        self.book(people=4, date=self.day + timedelta(days=1))
        self.assertEqual(Booking.objects.count(), 3)
        Booking.objects.filter(people=6).update(status='cancelled')
        self.book(people=6)
        self.assertEqual(Booking.objects.count(), 4)

    def test_same_form_twice_when_it_took_the_last_places(self):
        self.set(places_per_date=6)
        token = uuid.uuid4()
        self.book(token=token)
        self.assertContains(self.book(token=token), 'already have')
        self.assertEqual(Booking.objects.count(), 1)

    def test_closed_dates(self):
        Closure.objects.create(package=self.t, starts=self.day, ends=self.day + timedelta(days=5), reason='Monsoon')
        for n in (0, 5):
            self.refused('This trek is closed', date=self.day + timedelta(days=n))
        self.assertContains(self.client.get(f'/treks/{self.t.pk}/'), 'Monsoon')
        self.book(date=self.day + timedelta(days=6))
        self.assertEqual(Booking.objects.count(), 1)

    def test_paused_trek_is_shown_but_not_booked(self):
        self.set(bookable=False)
        self.assertNotContains(self.client.get(f'/treks/{self.t.pk}/'), 'Book Now')
        self.assertRedirects(self.client.get(f'/treks/{self.t.pk}/book/'), f'/treks/{self.t.pk}/')
        self.refused('not taking bookings')


class PageTests(PackageCase):
    def test_facilities_included_and_not_included(self):
        self.assertEqual(self.t.facilities.count(), 7)
        permit = Facility.objects.get(icon='permit')
        self.t.facilities.remove(permit)
        page = self.client.get(f'/treks/{self.t.pk}/')
        self.assertEqual(list(page.context['not_included']), [permit])
        self.assertContains(page, f'<li>{permit.name}</li>', html=True)
        Facility.objects.create(name='Oxygen')
        self.assertContains(self.client.get(f'/treks/{self.t.pk}/'), 'Oxygen')

    def test_card(self):
        page = self.client.get('/treks/')
        for text in ('Annapurna region, Kaski', '5 days, Moderate', 'NPR 38,000', 'NPR 3,00,000', 'Emergency support', 'View Details', 'Book Now'):
            self.assertContains(page, text)

    def test_list_does_not_ask_the_database_for_each_trek(self):
        with CaptureQueriesContext(connection) as many:
            self.client.get('/treks/')
        TrekPackage.objects.exclude(pk=self.t.pk).delete()
        with CaptureQueriesContext(connection) as one:
            self.client.get('/treks/')
        self.assertEqual(len(many), len(one))

    def test_choosing_another_trek_keeps_what_was_typed(self):
        other = TrekPackage.objects.get(name='Gokyo Lakes')
        page = self.book(trek=other.pk, special_requests='No nuts')
        self.assertEqual((page.context['t'], Booking.objects.count()), (other, 0))
        self.assertContains(page, 'No nuts')
        self.assertContains(page, f'action="/treks/{other.pk}/book/"')
        for bad in ('0', 'x', '99999'):
            self.assertEqual(self.book(trek=bad).status_code, 404)

    def test_seed_fills_old_sample_treks_once(self):
        self.set(location='', description='', group_price_npr=None)
        call_command('seed_treks', verbosity=0)
        self.t.refresh_from_db()
        self.assertEqual((self.t.group_price_npr, self.t.location), (323000, 'Annapurna region, Kaski'))
        self.set(location='', description='', group_price_npr=None, is_sample=False)
        call_command('seed_treks', verbosity=0)
        self.t.refresh_from_db()
        self.assertIsNone(self.t.group_price_npr)

    def test_update_only_removes_untouched_sample_text(self):
        step = importlib.import_module('treks.migrations.0005_usual_facilities')
        self.set(included=step.OLD_INCLUDED.replace('\n', '\r\n'), excluded='Tips\r\nPermits, until confirmed')
        other = TrekPackage.objects.exclude(pk=self.t.pk).first()
        TrekPackage.objects.filter(pk=other.pk).update(included='My own list')
        step.add(apps, None)
        self.t.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual((self.t.included, self.t.excluded, other.included), ('', 'Tips', 'My own list'))


class EmailTests(PackageCase):
    def test_customer_gets_the_details(self):
        self.book(special_requests='Vegetarian & <b>early</b> start')
        b, email = Booking.objects.get(), mail.outbox[0]
        self.assertEqual(email.to, ['m@example.com'])
        for text in (f'Booking number: {b.pk}', 'NPR 3,00,000', 'Vegetarian & <b>early</b> start', f'/bookings/{b.token}/', 'not confirmed yet'):
            self.assertIn(text, email.body)
        page = self.client.get(f'/bookings/{b.token}/')
        self.assertContains(page, 'Booking request received')
        self.assertContains(page, '&lt;b&gt;early')
        self.assertNotContains(page, 'sent the details')

    @override_settings(MAIL_READY=True)
    def test_broken_mail_server_does_not_lose_the_booking(self):
        self.assertContains(self.book(), 'We also sent the details to m@example.com')
        with patch('treks.emails.send_mail', side_effect=OSError('down')), self.assertLogs('treks.emails', 'ERROR'):
            self.assertNotContains(self.book(), 'sent the details')
        self.assertEqual(Booking.objects.count(), 2)

    def test_staff_changes_are_emailed(self):
        self.book()
        b = Booking.objects.get()
        self.client.force_login(User.objects.create_superuser('boss'))
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post('/admin/treks/booking/', {'action': 'confirm', '_selected_action': b.pk})
        self.assertIn('Your trek is confirmed', mail.outbox[-1].subject)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post('/admin/treks/booking/', {'action': 'cancel', '_selected_action': b.pk})
        self.assertIn('cancelled', mail.outbox[-1].subject)
        self.assertEqual(len(mail.outbox), 3)


class StaffTests(PackageCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(User.objects.create_superuser('boss'))

    def edit(self, b, **data):
        with self.captureOnCommitCallbacks(execute=True):
            reply = self.client.post(f'/admin/treks/booking/{b.pk}/change/', {
                'status': b.status, 'date': b.date, 'people': b.people, 'name': b.name, 'email': b.email, 'phone': b.phone, 'guide': '',
                'payments-TOTAL_FORMS': 0, 'payments-INITIAL_FORMS': 0, 'advance_npr': b.advance_npr, 'staff_note': '', **data})
        b.refresh_from_db()
        return reply

    def test_group_total_stays_fixed_when_people_change(self):
        self.book()
        b = Booking.objects.get()
        sent = len(mail.outbox)
        self.assertEqual(self.edit(b, people=8).status_code, 302)
        self.assertEqual((b.people, b.total_npr, len(mail.outbox)), (8, 300000, sent + 1))
        self.assertContains(self.edit(b, people=13), 'for 4 to 12 people')
        self.edit(b, staff_note='Called')
        self.assertEqual(len(mail.outbox), sent + 1)
        invoice = self.client.get(f'/admin/treks/booking/{b.pk}/invoice/')
        self.assertContains(invoice, 'group package for 8 people')

    def test_staff_cannot_overfill_a_date_or_bring_back_a_cancelled_booking_to_a_full_one(self):
        self.set(places_per_date=10)
        self.book()
        first = Booking.objects.get()
        self.edit(first, status='cancelled')
        self.book(people=8)
        second = Booking.objects.exclude(pk=first.pk).get()
        self.assertContains(self.edit(first, status='new'), 'Only 2 places are left')
        self.assertContains(self.edit(second, people=11), 'Only 10 places are left')
        self.set(places_per_date=5)  # a later, lower limit does not block small edits
        self.assertEqual(self.edit(second, staff_note='Hi').status_code, 302)

    def test_package_form(self):
        page = self.client.get('/admin/treks/trekpackage/add/')
        self.assertContains(page, 'type="checkbox" name="facilities"', 7)
        self.assertEqual(len(page.context['adminform'].form.initial['facilities']), 7)
        data = {'name': 'Rara Lake', 'location': 'Mugu', 'summary': 'x', 'description': 'x', 'price_npr': 90000, 'max_people': 20, 'group_price_npr': 700000,
                'group_size': 10, 'group_min': 2, 'group_max': 12, 'duration_days': 9, 'difficulty': 'moderate', 'safety': 'x', 'active': 'on', 'bookable': 'on',
                'facilities': [f.pk for f in Facility.objects.all()[:3]]}
        for prefix in ('places', 'days', 'closures', 'gallery'):
            data |= {f'{prefix}-TOTAL_FORMS': 0, f'{prefix}-INITIAL_FORMS': 0}
        self.assertContains(self.client.post('/admin/treks/trekpackage/add/', {**data, 'group_size': 15}), 'recommended group size must be between')
        self.assertContains(self.client.post('/admin/treks/trekpackage/add/', {**data, 'group_price_npr': 0}), 'greater than or equal to 1')
        self.assertEqual(self.client.post('/admin/treks/trekpackage/add/', data).status_code, 302)
        t = TrekPackage.objects.get(name='Rara Lake')
        self.assertEqual(t.facilities.count(), 3)
        self.assertContains(self.client.get('/treks/'), 'NPR 7,00,000')

    def test_role_can_manage_facilities(self):
        call_command('setup_roles', verbosity=0)
        group = Group.objects.get(name='Trek coordinator')
        group.permissions.remove(*group.permissions.filter(codename__endswith='_facility'))
        call_command('setup_roles', update=True, verbosity=0)
        user = User.objects.create(username='helper', is_staff=True)
        user.groups.add(group)
        self.client.force_login(user)
        self.assertEqual(self.client.get('/admin/treks/facility/').status_code, 200)

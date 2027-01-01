import sqlite3
import tempfile
from datetime import date, datetime
from io import BytesIO
from pathlib import Path

from django.contrib import admin
from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from shop.models import Category, Order, OrderItem, Payment, Product
from treks.models import Booking, Guide, TrekPackage
from website.models import AboutPage, Banner, Faq, Post, Subscriber, Testimonial

from . import charts, exports, reports
from .models import Customer, StaffMember


class PortalTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_demo', verbosity=0)
        call_command('seed_treks', verbosity=0)
        call_command('setup_roles', verbosity=0, stdout=BytesIOText())
        cls.boss = User.objects.create_superuser('boss', password='Trail-9917')
        cls.maya = User.objects.create_user('maya', 'maya@example.com', first_name='Maya')
        cls.order = cls.sell(16650, date(2026, 3, 10))
        cls.sell(1000, date(2026, 3, 10), status='cancelled')
        cls.sell(5000, date(2026, 5, 2), paid=False)
        t = TrekPackage.objects.get(name='Mardi Himal')
        cls.booking = Booking.objects.create(package=t, package_name=t.name, user=cls.maya, name='Maya', email='m@example.com', phone='98', people=2,
                                             date=date(2026, 6, 1), price_npr=t.price_npr, total_npr=2 * t.price_npr)

    @classmethod
    def sell(cls, total, day, status='delivered', paid=True):
        noon = timezone.make_aware(datetime.combine(day, datetime.min.time().replace(hour=1)))  # 01:00 in Nepal is the day before in UTC
        order = Order.objects.create(user=cls.maya, name='Maya', phone='98', address='Patan', delivery_area='Kathmandu', delivery_fee_npr=150,
                                     total_npr=total, status=status)
        Order.objects.filter(pk=order.pk).update(created_at=noon)
        OrderItem.objects.create(order=order, product_name='=Tent', unit_price_npr=total - 150, quantity=1)
        if paid and status != 'cancelled':
            Payment.objects.create(order=order, amount_npr=total, status='verified', verified_at=noon)
        return order

    def role(self, name):
        user = User.objects.create(username=name, is_staff=True)
        user.groups.add(Group.objects.get(name=name))
        self.client.force_login(user)
        return user


class BytesIOText:
    def write(self, text):
        pass

    def flush(self):
        pass


class AccessTests(PortalTestCase):
    def pages(self):
        for model in admin.site._registry:
            yield reverse(f'admin:{model._meta.app_label}_{model._meta.model_name}_changelist')
        yield from ('/admin/', '/admin/reports/', '/admin/reports/sales/', '/admin/backup/', '/admin/password_change/',
                    f'/admin/shop/order/{self.order.pk}/invoice/', f'/admin/treks/booking/{self.booking.pk}/invoice/')

    def test_visitors_and_customers_are_kept_out_of_every_page(self):
        for user in (None, self.maya):
            if user:
                self.client.force_login(user)
            for url in self.pages():
                reply = self.client.get(url)
                self.assertEqual(reply.status_code, 302, url)
                self.assertTrue(reply.url.startswith('/admin/login/'), url)

    def test_owner_can_open_every_list_add_page_and_record(self):
        self.client.force_login(self.boss)
        Guide.objects.create(name='Pemba', phone='98')
        Banner.objects.create(title='x', place='promo')
        AboutPage.objects.create(body='x')
        Faq.objects.create(question='x', answer='x')
        Testimonial.objects.create(name='x', text='x')
        Post.objects.create(title='x', slug='x', summary='x', body='x')
        Subscriber.objects.create(email='x@example.com')
        for url in self.pages():
            self.assertEqual(self.client.get(url, follow=True).status_code, 200, url)
        request = self.client.get('/admin/').wsgi_request
        for model, page in admin.site._registry.items():
            base = f'admin:{model._meta.app_label}_{model._meta.model_name}'
            if page.has_add_permission(request):
                self.assertEqual(self.client.get(reverse(f'{base}_add')).status_code, 200, model)
            found = model._default_manager.first()
            if found:
                self.assertEqual(self.client.get(reverse(f'{base}_change', args=[found.pk])).status_code, 200, model)
            if page.search_fields:
                self.assertEqual(self.client.get(reverse(f'{base}_changelist'), {'q': 'maya'}).status_code, 200, model)

    def test_each_role_sees_only_its_part(self):
        may = {
            'Shop manager': (['shop/order/', 'shop/coupon/', 'portal/customer/', 'reports/sales/'], ['treks/booking/', 'website/post/', 'reports/bookings/']),
            'Trek coordinator': (['treks/booking/', 'treks/guide/', 'reports/treks/'], ['shop/order/', 'reports/sales/', 'reports/revenue/']),
            'Accountant': (['shop/payment/', 'shop/order/', 'reports/revenue/'], ['shop/product/', 'treks/guide/']),
            'Content editor': (['website/post/', 'website/banner/'], ['shop/payment/', 'portal/customer/', 'reports/sales/', 'reports/']),
        }
        for name, (yes, no) in may.items():
            self.role(name)
            self.assertEqual(self.client.get('/admin/').status_code, 200)
            for url in yes:
                self.assertEqual(self.client.get(f'/admin/{url}').status_code, 200, (name, url))
            for url in no + ['portal/staffmember/', 'auth/group/', 'backup/', 'admin/logentry/']:
                self.assertEqual(self.client.get(f'/admin/{url}').status_code, 403, (name, url))
        self.assertNotContains(self.client.get('/admin/'), 'Total revenue')

    def test_accountant_cannot_change_an_order(self):
        self.role('Accountant')
        self.assertEqual(self.client.post(f'/admin/shop/order/{self.order.pk}/change/', {'status': 'cancelled'}).status_code, 403)

    def test_wrong_passwords_are_limited(self):
        cache.clear()
        self.addCleanup(cache.clear)
        login = lambda password: self.client.post('/admin/login/', {'username': 'boss', 'password': password})  # noqa: E731
        for _ in range(5):
            self.assertContains(login('wrong'), 'correct username and password')
        self.assertContains(login('Trail-9917'), 'Too many wrong tries')
        cache.clear()
        self.assertEqual(login('Trail-9917').status_code, 302)


class PeopleTests(PortalTestCase):
    def test_customer_page_has_history_and_cannot_make_staff(self):
        self.role('Shop manager')
        url = f'/admin/portal/customer/{self.maya.pk}/change/'
        page = self.client.get(url)
        self.assertContains(page, 'Order history')
        self.assertContains(page, 'Patan, Kathmandu')
        self.assertEqual(self.client.get(f'/admin/portal/customer/{self.boss.pk}/change/').status_code, 302)  # staff are not customers
        formsets = {f'{p}-{k}': 0 for p in ('orders', 'bookings') for k in ('TOTAL_FORMS', 'INITIAL_FORMS')}
        reply = self.client.post(url, {'first_name': 'M', 'last_name': 'R', 'email': 'new@example.com', 'is_active': 'on',
                                       'is_staff': 'on', 'is_superuser': 'on', **formsets})
        self.assertEqual(reply.status_code, 302)
        self.maya.refresh_from_db()
        self.assertEqual((self.maya.email, self.maya.is_staff, self.maya.is_superuser), ('new@example.com', False, False))

    def test_blocked_customer_is_logged_out(self):
        phone = self.client_class()
        phone.force_login(self.maya)
        self.client.force_login(self.boss)
        self.client.post('/admin/portal/customer/', {'action': 'block', '_selected_action': self.maya.pk})
        self.assertEqual(phone.get('/account/').status_code, 302)
        self.assertEqual(LogEntry.objects.count(), 1)

    def test_owner_adds_staff_and_resets_a_password(self):
        self.client.force_login(self.boss)
        reply = self.client.post('/admin/portal/staffmember/add/', {'username': 'sita', 'usable_password': 'true',
                                                                    'password1': 'Trail-9917', 'password2': 'Trail-9917'})
        sita = StaffMember.objects.get(username='sita')
        self.assertRedirects(reply, f'/admin/portal/staffmember/{sita.pk}/change/')
        reply = self.client.post(f'/admin/portal/staffmember/{sita.pk}/password/', {'usable_password': 'true', 'password1': 'Ridge-4410', 'password2': 'Ridge-4410',
                                                                                    'set-password': '1'})
        self.assertEqual(reply.status_code, 302)
        sita.refresh_from_db()
        self.assertTrue(sita.check_password('Ridge-4410'))
        self.assertFalse(Customer.objects.filter(username='sita').exists())


class ReportTests(PortalTestCase):
    dates = {'start': '2026-03-01', 'end': '2026-05-31', 'each': 'month'}

    def test_figures(self):
        start, end = date(2026, 3, 1), date(2026, 5, 31)
        self.assertEqual([r[1:] for r in reports.sales(start, end, 'month').rows], [[1, 16500, 0, 150, 16650], [0, 0, 0, 0, 0], [1, 4850, 0, 150, 5000]])
        self.assertEqual(reports.sales(start, end, 'month').totals, ['Total', 2, 21350, 0, 300, 21650])
        self.assertEqual([r[4] for r in reports.revenue(start, end, 'month').rows], [16650, 0, 0])
        self.assertEqual(reports.sales(date(2026, 3, 10), date(2026, 3, 10), 'day').rows[0][1], 1)  # Nepal's day, not UTC's
        self.assertEqual([r[0] for r in reports.sales(date(2026, 3, 10), date(2026, 3, 17), 'week').rows], ['Week of 09 Mar 2026', 'Week of 16 Mar 2026'])
        self.assertEqual(reports.products(start, end, 'month').rows, [['=Tent', 2, 21350]])

    def test_refunds_come_off_revenue(self):
        Payment.objects.create(order=self.order, kind='refund', amount_npr=650, status='verified', verified_at=timezone.now())
        Payment.objects.create(order=self.order, amount_npr=999, status='pending')
        self.assertEqual(reports.total_revenue(), 16000)

    def test_every_report_shows_and_downloads(self):
        self.client.force_login(self.boss)
        for kind in reports.REPORTS:
            for each in ('day', 'week', 'month'):
                self.assertEqual(self.client.get(f'/admin/reports/{kind}/', {**self.dates, 'each': each}).status_code, 200)
            book = load_workbook(BytesIO(self.client.get(f'/admin/reports/{kind}/', {**self.dates, 'file': 'excel'}).content))
            self.assertEqual(book.active['A5'].font.bold, True)
            self.assertTrue(self.client.get(f'/admin/reports/{kind}/', {**self.dates, 'file': 'pdf'}).content.startswith(b'%PDF'))

    def test_excel_text_never_runs_as_a_formula(self):
        data = exports.excel(reports.products(date(2026, 3, 1), date(2026, 5, 31), 'month'), '')
        cell = load_workbook(BytesIO(data)).active['A6']
        self.assertEqual((cell.value, cell.data_type), ('=Tent', 's'))

    def test_bad_dates_are_explained(self):
        self.client.force_login(self.boss)
        for start, end, text in (('2026-05-01', '2026-04-01', 'cannot be before'), ('2010-01-01', '2026-01-01', 'three years'), ('x', 'y', 'valid date')):
            self.assertContains(self.client.get('/admin/reports/sales/', {'start': start, 'end': end}), text)
        self.assertEqual(self.client.get('/admin/reports/nothing/').status_code, 404)

    def test_chart_axis(self):
        self.assertEqual([charts.scale(n)[0] for n in (0, 3, 9, 16650, 100000)], [4, 4, 20, 20000, 200000])
        self.assertFalse(charts.columns([('a', 0)])['any'])


class BackupTests(TransactionTestCase):  # SQLite cannot copy itself inside the transaction TestCase uses
    def test_owner_downloads_a_working_copy(self):
        self.client.force_login(User.objects.create_superuser('boss'))
        Category.objects.bulk_create([Category(name='a'), Category(name='b')])
        data = self.client.post('/admin/backup/').content
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'copy.sqlite3'
            path.write_bytes(data)
            copy = sqlite3.connect(path)
            self.assertEqual(copy.execute('select count(*) from shop_category').fetchone()[0], 2)
            copy.close()
        self.assertEqual(LogEntry.objects.get().object_repr[:9], 'trek-gear')


class CatalogueTests(PortalTestCase):
    def test_add_edit_and_delete_a_product(self):
        self.client.force_login(self.boss)
        data = {'name': 'Tarp', 'category': Category.objects.first().pk, 'description': 'x', 'price_npr': 900, 'discount_percent': 5, 'stock': 1,
                'images-TOTAL_FORMS': 0, 'images-INITIAL_FORMS': 0}
        self.client.post('/admin/shop/product/add/', data)
        p = Product.objects.get(name='Tarp')
        self.assertEqual(self.client.post(f'/admin/shop/product/{p.pk}/change/', {**data, 'discount_percent': 95}).status_code, 200)
        self.client.post(f'/admin/shop/product/{p.pk}/change/', {**data, 'stock': 7})
        p.refresh_from_db()
        self.assertEqual((p.stock, p.discount_percent), (7, 5))
        self.client.post(f'/admin/shop/product/{p.pk}/delete/', {'post': 'yes'})
        self.assertFalse(Product.objects.filter(name='Tarp').exists())

    def test_dashboard_numbers_come_from_the_database(self):
        self.client.force_login(self.boss)
        page = self.client.get('/admin/')
        board = page.context['board']
        self.assertEqual(board['revenue'], 16650)
        self.assertEqual({c['label']: c['count'] for c in board['totals']}, {'Total customers': 1, 'Total products': Product.objects.count(), 'Trek bookings': 1, 'Confirmed bookings': 0})
        self.assertEqual(board['popular'][0]['label'], 'Mardi Himal')
        self.assertEqual(len(board['revenue_chart']['points']), 12)

import re
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone, translation

from shop.models import CustomerDetails, Order, OrderItem, Payment, Product, Review, ShopInfo
from treks.models import Booking, Closure, Destination, Guide, TrekPackage

from .management.commands.compile_nepali import pack, read
from .models import AboutPage, Banner, ContactMessage, GalleryPhoto, Post, TeamMember


class SiteCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        for name in ('seed_demo', 'seed_treks', 'seed_content'):
            call_command(name, verbosity=0, stdout=StringIO())
        cls.maya = User.objects.create_user('maya', 'maya@example.com', 'Trail-9917', first_name='Maya')
        cls.other = User.objects.create_user('other')
        cls.boss = User.objects.create_superuser('boss')
        cls.trek = TrekPackage.objects.get(name='Mardi Himal')
        cls.tent = Product.objects.get(name='Two-Person Camp Tent')

    def setUp(self):
        cache.clear()

    def order(self, status='delivered', user=None, product=None, quantity=1):
        order = Order.objects.create(user=user or self.maya, name='Maya', phone='98', address='Patan', delivery_area='x', delivery_fee_npr=0, total_npr=16500, status=status)
        OrderItem.objects.create(order=order, product=product or self.tent, product_name='Tent', unit_price_npr=16500, quantity=quantity)
        return order

    def booking(self, status='completed', user=None):
        return Booking.objects.create(package=self.trek, package_name=self.trek.name, user=user or self.maya, name='Maya', email='m@example.com', phone='98', people=2,
                                      date=timezone.localdate(), price_npr=100, total_npr=200, status=status)


class PageTests(SiteCase):
    def test_every_link_on_the_main_pages_works(self):
        seen, todo = set(), ['/']
        while todo:
            url = todo.pop()
            if url in seen:
                continue
            seen.add(url)
            page = self.client.get(url)
            self.assertIn(page.status_code, (200, 302), url)
            if page.status_code == 200 and '?' not in url:
                links = re.findall(r'href="(/[^"#]*)', page.content.decode())
                todo += [x.replace('&amp;', '&') for x in links if not x.startswith(('/static/', '/media/'))]
        for url in ('/destinations/everest/', '/price-calculator/', '/gallery/', '/contact/', '/blog/altitude-basics/', f'/treks/{self.trek.pk}/'):
            self.assertIn(url, seen)

    def test_starter_content_never_overwrites(self):
        AboutPage.objects.update(body='Mine')
        Destination.objects.filter(slug='everest').update(name='Khumbu')
        TrekPackage.objects.filter(pk=self.trek.pk).update(destination=None, best_season='All year')
        call_command('seed_content', verbosity=0)
        self.trek.refresh_from_db()
        self.assertEqual((AboutPage.objects.get().body, Destination.objects.get(slug='everest').name, self.trek.destination, self.trek.best_season), ('Mine', 'Khumbu', None, 'All year'))

    def test_hidden_things_stay_hidden(self):
        Destination.objects.filter(slug='everest').update(active=False)
        GalleryPhoto.objects.create(image='gallery/x.jpg', title='Secret', description='x', category='trails', active=False)
        TeamMember.objects.create(name='Gone Person', role='x', active=False)
        Guide.objects.create(name='Private Guide', phone='9811111111')
        Guide.objects.create(name='Pemba', phone='9822222222', on_website=True)
        self.assertEqual(self.client.get('/destinations/everest/').status_code, 404)
        self.assertNotContains(self.client.get('/gallery/'), 'Secret')
        page = self.client.get('/about/')
        for text in ('Gone Person', 'Private Guide', '9822222222'):
            self.assertNotContains(page, text)
        self.assertContains(page, 'Pemba')

    def test_trek_filters(self):
        def names(**query):
            return {t.name for t in self.client.get('/treks/', query).context['treks']}
        self.assertEqual(names(destination='everest'), {'Everest Base Camp', 'Gokyo Lakes'})
        self.assertEqual(names(q='mustang'), {'Upper Mustang'})
        self.assertEqual(names(difficulty='easy'), {'Ghorepani Poon Hill'})
        self.assertEqual(names(days=5, budget=50000), {'Ghorepani Poon Hill'})
        self.assertEqual(len(names(difficulty='x', days='-1', destination='none', page='z')), 8)
        self.assertEqual(self.client.get('/treks/', {'sort': 'price-high'}).context['treks'][0].name, 'Upper Mustang')

    def test_search_and_blog(self):
        page = self.client.get('/search/', {'q': 'tent'})
        self.assertIn(self.tent, page.context['products'])
        self.assertContains(self.client.get('/search/', {'q': '<script>x'}), '&lt;script&gt;x')
        self.assertEqual([p.slug for p in self.client.get('/blog/', {'category': 'gear'}).context['posts']], ['what-to-pack-for-a-teahouse-trek'])
        self.assertEqual(len(self.client.get('/blog/', {'q': 'altitude sickness'}).context['posts']), 1)

    def test_changed_styles_get_a_new_address(self):
        for url in ('/', '/admin/login/'):
            self.assertRegex(self.client.get(url).content.decode(), r'/static/css/(site|admin)\.css\?v=\d+"')

    def test_sitemap_robots_and_notice(self):
        Post.objects.create(title='d', slug='draft-post', summary='s', body='b')
        Product.objects.filter(pk=self.tent.pk).update(active=False)
        page = self.client.get('/sitemap.xml')
        self.assertContains(page, '/destinations/everest/')
        self.assertNotContains(page, 'draft-post')
        self.assertNotContains(page, f'/product/{self.tent.pk}/')
        self.assertContains(self.client.get('/robots.txt'), 'Disallow: /admin/')
        Banner.objects.create(title='Closed for Dashain', place='notice')
        self.assertContains(self.client.get('/cart/'), 'Closed for Dashain')

    def test_saved_text_cannot_leave_the_search_engine_data(self):
        Product.objects.filter(pk=self.tent.pk).update(description='</script><script>alert(1)</script>')
        self.assertNotContains(self.client.get(f'/product/{self.tent.pk}/'), '<script>alert(1)')
        self.assertNotContains(self.client.get(f'/treks/{self.trek.pk}/'), '"offers":')  # sample prices are not offered to search engines


class CalculatorTests(SiteCase):
    def ask(self, **query):
        return self.client.get('/price-calculator/', {'trek': self.trek.pk, **query})

    def test_totals_come_from_the_saved_price(self):
        TrekPackage.objects.filter(pk=self.trek.pk).update(price_npr=40000, group_price_npr=300000)
        self.assertEqual(self.ask(people=3).context['total'], 120000)
        self.assertEqual(self.ask(people=9, pricing='group').context['total'], 300000)
        self.assertIsNone(self.ask(people=40).context['total'])
        TrekPackage.objects.filter(pk=self.trek.pk).update(group_price_npr=None)
        self.assertContains(self.ask(pricing='group'), 'no group price')

    def test_dates(self):
        day = timezone.localdate() + timedelta(days=30)
        TrekPackage.objects.filter(pk=self.trek.pk).update(places_per_date=6)
        self.assertEqual(self.ask(date=day, people=2).context['left'], 6)
        self.assertContains(self.ask(date=day, people=7), 'Only 6 places')
        Closure.objects.create(package=self.trek, starts=day, ends=day)
        page = self.ask(date=day, people=2)
        self.assertContains(page, 'This trek is closed')
        self.assertNotContains(page, 'Request this booking')

    def test_bad_values_and_no_treks(self):
        for bad in ({'trek': 'x'}, {'people': 'x'}, {'people': -1}, {'pricing': 'free'}, {'date': '2020-01-01'}):
            self.assertEqual(self.ask(**bad).status_code, 200)
        TrekPackage.objects.update(active=False)
        self.assertEqual(self.client.get('/price-calculator/').status_code, 200)

    def test_choice_is_carried_into_the_booking_form(self):
        day = (timezone.localdate() + timedelta(days=30)).isoformat()
        CustomerDetails.objects.create(user=self.maya, phone='9811111111')
        self.client.force_login(self.maya)
        page = self.client.get(f'/treks/{self.trek.pk}/book/', {'people': 4, 'date': day, 'pricing': 'group'})
        for text in ('value="4"', f'value="{day}"', 'value="9811111111"'):
            self.assertContains(page, text)


class ReviewTests(SiteCase):
    data = {'rating': 4, 'name': 'Maya R', 'text': 'Dry <b>all</b> night'}

    def write(self, **data):
        return self.client.post(f'/product/{self.tent.pk}/review/', {**self.data, **data}, follow=True)

    def test_only_real_buyers_may_review(self):
        self.assertEqual(self.client.post(f'/product/{self.tent.pk}/review/', self.data).status_code, 302)  # not logged in
        self.client.force_login(self.maya)
        self.order(status='new')
        self.order(user=self.other)
        self.assertContains(self.write(), 'after your order is delivered')
        self.assertEqual(Review.objects.count(), 0)
        self.order()
        self.assertContains(self.write(), 'after our team has checked it')
        self.assertEqual(Review.objects.get().status, 'pending')

    def test_trek_review_needs_a_completed_booking(self):
        self.client.force_login(self.maya)
        url = f'/treks/{self.trek.pk}/review/'
        self.booking(status='confirmed')
        self.client.post(url, self.data)
        self.assertEqual(Review.objects.count(), 0)
        self.booking()
        self.client.post(url, self.data)
        self.assertEqual(Review.objects.get().trek, self.trek)

    def test_staff_approve_and_an_edit_is_checked_again(self):
        self.client.force_login(self.maya)
        self.order()
        self.write(status='approved')  # the browser cannot approve
        url = f'/product/{self.tent.pk}/'
        anyone = self.client_class()
        self.assertNotContains(anyone.get(url), 'all night')
        boss = self.client_class()
        boss.force_login(self.boss)
        boss.post('/admin/shop/review/', {'action': 'approve', '_selected_action': Review.objects.get().pk})
        self.assertContains(anyone.get(url), 'Dry &lt;b&gt;all&lt;/b&gt; night')
        self.assertContains(anyone.get('/'), 'Maya R')
        self.assertEqual(anyone.get(url).context['p'].rating, 4)
        self.write(text='Changed', rating=1)
        self.assertEqual((Review.objects.get().status, Review.objects.get().rating), ('pending', 1))
        self.assertNotContains(anyone.get(url), 'Changed')

    def test_bad_ratings_are_refused(self):
        self.client.force_login(self.maya)
        self.order()
        for rating in (0, 6, 'x', ''):
            self.write(rating=rating)
        self.assertEqual(Review.objects.count(), 0)


class CustomerTests(SiteCase):
    def test_wishlist(self):
        url = f'/wishlist/{self.tent.pk}/'
        self.assertEqual(self.client.post(url).status_code, 302)
        self.client.force_login(self.maya)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertRedirects(self.client.post(url, {'next': 'https://evil.example/'}), '/wishlist/')
        self.assertContains(self.client.get('/wishlist/'), self.tent.name)
        self.client.post(url)
        self.assertFalse(self.client.get('/wishlist/').context['products'])

    def test_popular_products_count_real_sales_only(self):
        poles = Product.objects.get(name='Folding Trekking Poles')
        self.order(quantity=2)
        self.order(product=poles, quantity=9, status='cancelled')
        found = self.client.get('/shop/', {'sort': 'popular'}).context['products']
        self.assertEqual((found[0], found[0].sold), (self.tent, 2))
        self.assertFalse(self.client.get('/').context['best_selling'])

    def test_invoices_are_private(self):
        order, booking = self.order(), self.booking()
        Payment.objects.create(order=order, amount_npr=500, status='verified', verified_at=timezone.now())
        self.assertEqual(self.client.get(f'/orders/{order.pk}/invoice/').status_code, 302)
        self.client.force_login(self.maya)
        self.assertContains(self.client.get(f'/orders/{order.pk}/invoice/'), f'OR-{order.pk:05}')
        self.assertContains(self.client.get(f'/bookings/{booking.token}/invoice/'), f'TB-{booking.pk:05}')
        page = self.client.get('/account/payments/')
        self.assertEqual(len(page.context['rows']), 1)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(f'/orders/{order.pk}/invoice/').status_code, 404)
        self.assertEqual(len(self.client.get('/account/payments/').context['rows']), 0)

    def test_details_are_saved_and_fill_in_checkout(self):
        self.client.force_login(self.maya)
        self.client.post('/account/profile/', {'email': 'maya@example.com', 'phone': '9812345678', 'address': 'Patan 3', 'country': 'Nepal'})
        self.client.post(f'/cart/add/{self.tent.pk}/', {'quantity': 1})
        page = self.client.get('/checkout/')
        self.assertContains(page, 'value="9812345678"')
        self.assertContains(page, 'value="Patan 3"')

    def test_change_password(self):
        self.client.force_login(self.maya)
        form = {'old_password': 'wrong', 'new_password1': 'Ridge-4410', 'new_password2': 'Ridge-4410'}
        self.assertEqual(self.client.post('/account/password/change/', form).status_code, 200)
        self.assertRedirects(self.client.post('/account/password/change/', {**form, 'old_password': 'Trail-9917'}), '/account/')
        self.maya.refresh_from_db()
        self.assertTrue(self.maya.check_password('Ridge-4410'))

    def test_wrong_customer_passwords_are_limited(self):
        for _ in range(5):
            self.client.post('/account/login/', {'username': 'maya', 'password': 'wrong'})
        self.assertContains(self.client.post('/account/login/', {'username': 'maya', 'password': 'Trail-9917'}), 'Too many wrong tries')


class ContactTests(SiteCase):
    data = {'name': 'Asha', 'email': 'a@example.com', 'subject': 'Boots', 'text': 'Size 44?'}

    def test_message_is_saved_for_staff(self):
        self.assertContains(self.client.post('/contact/', self.data, follow=True), 'We have your message')
        self.client.force_login(self.boss)
        self.assertContains(self.client.get('/admin/website/contactmessage/'), 'Boots')

    def test_robots_bad_details_and_floods(self):
        self.client.post('/contact/', {**self.data, 'website': 'spam'})
        self.client.post('/contact/', {**self.data, 'email': 'x'})
        self.assertEqual(ContactMessage.objects.count(), 0)
        for _ in range(7):
            self.client.post('/contact/', self.data)
        self.assertEqual(ContactMessage.objects.count(), 5)

    def test_contact_buttons(self):
        ShopInfo.objects.update(whatsapp='+977 9800000000', facebook='https://facebook.com/x', is_sample=False)
        page = self.client.get('/contact/')
        self.assertContains(page, 'https://wa.me/9779800000000')
        self.assertContains(page, 'https://facebook.com/x')
        self.assertContains(page, 'google.com/maps?q=')


class ChoiceTests(SiteCase):
    def test_currency(self):
        self.client.post('/currency/', {'currency': 'npr'})
        self.assertContains(self.client.get('/shop/'), 'NPR 16,500 <span class="rupees">about $110</span>')
        self.assertIn(self.tent, self.client.get('/shop/', {'min_price': 16500, 'max_price': 16500}).context['products'])
        self.client.post('/currency/', {'currency': 'usd'})
        self.assertContains(self.client.get('/treks/'), '$381 <span class="rupees">NPR 57,000</span>')
        self.client.post('/currency/', {'currency': 'x'})
        self.assertEqual(self.client.session['currency'], 'usd')

    def test_nepali_pages_and_english_admin(self):
        self.client.post('/i18n/setlang/', {'language': 'ne', 'next': '/'})
        for url in ('/', '/treks/', '/contact/', '/price-calculator/', f'/treks/{self.trek.pk}/', f'/product/{self.tent.pk}/'):
            self.assertContains(self.client.get(url), 'पदयात्रा')
        self.client.force_login(self.boss)
        self.assertContains(self.client.get('/admin/'), 'Dashboard')
        self.assertContains(self.client.get('/admin/treks/trekpackage/'), 'Moderate')
        translation.activate('en')

    def test_every_text_has_a_translation(self):
        folder = settings.BASE_DIR / 'locale' / 'ne' / 'LC_MESSAGES'
        known = read(folder / 'django.po')
        self.assertEqual((folder / 'django.mo').read_bytes(), pack(known), 'Run: python manage.py compile_nepali')
        for page in (settings.BASE_DIR / 'templates').rglob('*.html'):
            for text in re.findall(r'{% translate "([^"]+)" %}', page.read_text(encoding='utf-8')):
                self.assertIn(text, known, page.name)
        for english, nepali in known.items():
            self.assertEqual(sorted(re.findall(r'%\(\w+\)s', english)), sorted(re.findall(r'%\(\w+\)s', nepali)), english)


class WeatherTests(SiteCase):
    def test_forecast_is_kept_for_an_hour(self):
        reply = (b'{"daily": {"time": ["2027-01-01"], "weather_code": [75], "temperature_2m_max": [-4.6], "temperature_2m_min": [-12.2],'
                 b' "precipitation_probability_max": [80]}}')
        with patch('treks.weather.urlopen') as web:
            web.return_value.__enter__.return_value.read.return_value = reply
            for _ in range(2):
                page = self.client.get(f'/treks/{self.trek.pk}/weather/')
                self.assertContains(page, 'Snow')
                self.assertContains(page, '-5')
            self.assertEqual(web.call_count, 1)

    def test_a_broken_service_shows_nothing(self):
        for broken in ({'side_effect': OSError}, {}):
            cache.clear()
            with patch('treks.weather.urlopen', **broken) as web:
                if not broken:
                    web.return_value.__enter__.return_value.read.return_value = b'{"daily": {}}'
                self.assertEqual(self.client.get(f'/treks/{self.trek.pk}/weather/').content.strip(), b'')

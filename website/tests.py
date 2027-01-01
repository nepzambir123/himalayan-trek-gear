from datetime import timedelta
from io import BytesIO

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from openpyxl import load_workbook

from .models import AboutPage, Banner, Faq, Post, Subscriber, Testimonial


class WebsiteTests(TestCase):
    def setUp(self):
        call_command('seed_demo', verbosity=0)
        self.today = timezone.localdate()

    def test_home_shows_only_live_content(self):
        day = timedelta(days=1)
        Banner.objects.create(title='Winter treks', image='banners/x.jpg', button='Look', link='/treks/')
        Banner.objects.create(title='Old promo', place='promo', starts=self.today - 5 * day, ends=self.today - day)
        Banner.objects.create(title='New promo', place='promo')
        Testimonial.objects.create(name='Asha', text='Good trip', active=True)
        Testimonial.objects.create(name='Hidden person', text='Not yet')
        page = self.client.get('/')
        for text in ('Winter treks', 'New promo', 'Asha'):
            self.assertContains(page, text)
        for text in ('Old promo', 'Hidden person', 'Discover the Himalayas'):
            self.assertNotContains(page, text)

    def test_dangerous_links_are_refused(self):
        for link in ('javascript:alert(1)', '//evil.example', '/\\evil.example', 'http://x.example'):
            with self.assertRaises(ValidationError, msg=link):
                Banner(title='x', place='promo', button='x', link=link).full_clean()
        Banner(title='x', place='promo', button='x', link='/shop/').full_clean()

    def test_menu_pages_work_before_and_after_they_are_written(self):
        for url in ('/about/', '/faq/', '/blog/', '/gallery/', '/contact/'):
            self.assertEqual(self.client.get(url).status_code, 200)
        AboutPage.objects.create(body='We are in <b>Kathmandu</b>')
        Faq.objects.create(question='Do you deliver?', answer='Yes')
        self.assertContains(self.client.get('/'), 'href="/about/"')
        self.assertContains(self.client.get('/about/'), '&lt;b&gt;Kathmandu')
        self.assertContains(self.client.get('/faq/'), 'Do you deliver?')

    def test_drafts_and_later_posts_are_hidden(self):
        for slug, published, day in (('live', True, 0), ('draft', False, 0), ('later', True, 3)):
            Post.objects.create(title=slug, slug=slug, summary='s', body='b', published=published, publish_on=self.today + timedelta(days=day))
            self.assertEqual(self.client.get(f'/blog/{slug}/').status_code, 200 if slug == 'live' else 404)
        self.assertEqual(len(self.client.get('/blog/').context['posts']), 1)

    def test_newsletter(self):
        for email in ('A@example.com', 'a@example.com', 'bad'):
            self.client.post('/newsletter/', {'email': email})
        s = Subscriber.objects.get()
        stop = f'/newsletter/stop/{s.token}/'
        self.client.get(stop)
        s.refresh_from_db()
        self.assertTrue(s.active)  # opening the link is not enough
        self.client.post(stop)
        s.refresh_from_db()
        self.assertFalse(s.active)
        self.client.force_login(User.objects.create_superuser('boss'))
        reply = self.client.post('/admin/website/subscriber/', {'action': 'export', '_selected_action': s.pk})
        self.assertEqual(load_workbook(BytesIO(reply.content)).active['A2'].value, 'a@example.com')

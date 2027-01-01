import base64
import hashlib
import json
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import TestCase, override_settings

from .models import Category, Product
from .storage import SupabaseStorage

BASE = 'https://demo.supabase.co'
MAYA = {'id': '11111111-1111-4111-8111-111111111111', 'email': 'maya@example.com'}
GOOD = 'Trail-9917-ridge'


class FakeSupabase:
    """Follows the rules of the real service that this site depends on."""

    def __init__(self):
        self.password, self.challenge, self.down, self.calls, self.files, self.buckets = GOOD, '', False, [], {}, []

    def __call__(self, request, timeout):
        if self.down:
            raise URLError('down')
        url = urlsplit(request.full_url)
        body = request.data
        if body and request.get_header('Content-type') == 'application/json':
            body = json.loads(body)
        self.calls.append((request.method, url, body, dict(request.header_items())))
        status, answer = self.answer(request.method, url, body, request)
        data = BytesIO(json.dumps(answer).encode())
        if status != 200:
            raise HTTPError(request.full_url, status, '', {}, data)
        return data

    def answer(self, method, url, body, request):
        path, kind = url.path, parse_qs(url.query).get('grant_type', [''])[0]
        session = {'access_token': 'AT', 'user': MAYA}
        if path.endswith(('/signup', '/recover')):
            self.challenge = body['code_challenge']
            return 200, MAYA if path.endswith('/signup') else {}
        if kind == 'password':
            return (200, session) if body['password'] == self.password else (400, {'error_code': 'invalid_credentials'})
        if kind == 'pkce':
            made = base64.urlsafe_b64encode(hashlib.sha256(body['code_verifier'].encode()).digest()).rstrip(b'=').decode()
            return (200, session) if made == self.challenge and body['auth_code'] == 'CODE' else (400, {'error_code': 'bad_code_verifier'})
        if path.endswith('/user') and request.get_header('Authorization') == 'Bearer AT':
            self.password = body['password']
            return 200, MAYA
        if path.endswith('/bucket'):
            if method == 'POST':
                self.buckets.append(body)
            return 200, self.buckets if method == 'GET' else {}
        if method == 'POST' and '/object/photos/' in path:
            self.files[path.split('/object/photos/')[1]] = body
            return 200, {}
        return 400, {}


@override_settings(SUPABASE_URL=BASE, SUPABASE_PUBLISHABLE_KEY='sb_publishable_x', SUPABASE_SECRET_KEY='sb_secret_x', SUPABASE_AUTH=True)
class FakeCase(TestCase):
    def setUp(self):
        self.api = FakeSupabase()
        fake = patch('shop.supabase.urlopen', self.api)
        fake.start()
        self.addCleanup(fake.stop)

    def log_in(self, password=GOOD, **data):
        return self.client.post('/account/login/', {'email': MAYA['email'], 'password': password, **data})

    def user_id(self):
        return self.client.session.get('_auth_user_id')


class SupabaseLoginTests(FakeCase):
    def test_log_in_twice_uses_one_customer(self):
        self.assertRedirects(self.log_in(next='/cart/'), '/cart/')
        self.client.post('/account/logout/')
        self.assertRedirects(self.log_in(next='https://evil.example/'), '/account/')
        user = User.objects.get()
        self.assertEqual((user.email, user.is_staff, user.has_usable_password()), (MAYA['email'], False, False))
        headers = self.api.calls[0][3]
        self.assertEqual(headers['Apikey'], 'sb_publishable_x')
        self.assertNotIn('Authorization', headers)

    def test_wrong_password_and_supabase_down(self):
        self.assertContains(self.log_in('wrong'), 'do not match')
        self.api.down = True
        self.assertContains(self.log_in(), 'Something went wrong')
        self.assertIsNone(self.user_id())

    def test_same_email_never_opens_a_staff_account(self):
        boss = User.objects.create_superuser('boss', MAYA['email'], 'x')
        self.log_in()
        self.assertNotEqual(self.user_id(), str(boss.pk))
        self.assertEqual(self.client.get('/admin/').status_code, 302)

    def test_blocked_customer_stays_out(self):
        self.log_in()
        self.client.post('/account/logout/')
        User.objects.update(is_active=False)
        self.assertContains(self.log_in(), 'do not match')

    def test_signup_link_logs_in_and_keeps_the_cart(self):
        p = Product.objects.create(category=Category.objects.create(name='Tents'), name='Tent', description='x', price_npr=100, stock=5)
        self.client.post(f'/cart/add/{p.pk}/', {'quantity': 2})
        self.client.post('/account/signup/', {'email': MAYA['email'], 'password': GOOD, 'next': '/cart/'})
        self.assertIsNone(self.user_id())
        sent = parse_qs(self.api.calls[-1][1].query)['redirect_to']
        self.assertEqual(sent, ['http://testserver/account/confirm/'])
        self.assertRedirects(self.client.get('/account/confirm/?code=CODE'), '/cart/')
        self.assertIsNotNone(self.user_id())
        self.assertEqual(self.client.session['cart'], {f'[{p.pk}, "", ""]': 2})

    def test_weak_password_is_refused_before_sending(self):
        self.client.post('/account/signup/', {'email': MAYA['email'], 'password': '12345678'})
        self.assertEqual(self.api.calls, [])

    def test_bad_links_do_not_log_in(self):
        for address in ('?code=CODE', '?error_code=otp_expired', ''):
            self.assertRedirects(self.client.get('/account/confirm/' + address), '/account/login/')
        self.client.post('/account/signup/', {'email': MAYA['email'], 'password': GOOD})
        self.assertRedirects(self.client.get('/account/confirm/?code=OTHER'), '/account/login/')
        self.assertIsNone(self.user_id())

    def test_reset_password_logs_out_other_devices(self):
        other = self.client_class()
        other.post('/account/login/', {'email': MAYA['email'], 'password': GOOD})
        self.assertEqual(other.get('/account/').status_code, 200)
        self.assertRedirects(self.client.get('/account/password/new/'), '/account/login/')
        self.client.post('/account/password/', {'email': MAYA['email']})
        self.assertRedirects(self.client.get('/account/confirm/?code=CODE'), '/account/password/new/')
        self.assertIsNone(self.user_id())
        self.assertRedirects(self.client.post('/account/password/new/', {'password': 'New-ridge-5521'}), '/account/login/')
        self.assertNotIn('reset_token', self.client.session)
        self.assertEqual(other.get('/account/').status_code, 302)
        self.assertRedirects(self.log_in('New-ridge-5521'), '/account/')

    def test_email_cannot_be_changed_only_on_the_site(self):
        self.log_in()
        self.client.post('/account/profile/', {'first_name': 'Maya', 'last_name': 'R', 'email': 'x@example.com'})
        user = User.objects.get()
        self.assertEqual((user.first_name, user.email), ('Maya', MAYA['email']))


class SupabasePhotoTests(FakeCase):
    def test_upload_gets_a_new_name_and_public_address(self):
        store = SupabaseStorage()
        one, two = (store.save('products/tent.jpg', ContentFile(b'photo')) for _ in range(2))
        self.assertNotEqual(one, two)
        self.assertEqual(store.url(one), f'{BASE}/storage/v1/object/public/photos/{one}')
        headers = self.api.calls[0][3]
        self.assertEqual((headers['Content-type'], headers['Apikey'], headers['X-upsert']), ('image/jpeg', 'sb_secret_x', 'false'))
        self.assertEqual(self.api.files[one], b'photo')

    def test_copy_photos_keeps_names_and_can_run_again(self):
        p = Product.objects.create(category=Category.objects.create(name='Tents'), name='Tent', description='x', price_npr=100)
        for name in ('products/a.jpg', 'products/gone.jpg'):
            p.images.create(image=name, description='x')
        with TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=Path(folder)):
            (Path(folder) / 'products').mkdir()
            (Path(folder) / 'products/a.jpg').write_bytes(b'a')
            for _ in range(2):
                out, err = StringIO(), StringIO()
                call_command('copy_photos', stdout=out, stderr=err)
        self.assertIn('Copied 1 of 2', out.getvalue())
        self.assertIn('gone.jpg', err.getvalue())
        self.assertEqual((self.api.files, len(self.api.buckets)), ({'products/a.jpg': b'a'}, 1))


class WithoutSupabaseTests(TestCase):
    def test_supabase_pages_are_off(self):
        self.assertEqual([self.client.get(f'/account/{x}/').status_code for x in ('confirm', 'password')], [404, 404])
        self.assertContains(self.client.get('/account/login/'), 'Username')

from django.test import SimpleTestCase

from config.database import is_ready, supabase

URL = 'postgresql://postgres.abc:[YOUR-PASSWORD]@aws-0-ap-south-1.pooler.supabase.com:5432/postgres'


class SupabaseAddressTests(SimpleTestCase):
    def test_address_copied_from_supabase(self):
        db = supabase(URL, 'p@ss/w#rd')
        self.assertEqual((db['USER'], db['PASSWORD'], db['PORT'], db['NAME']), ('postgres.abc', 'p@ss/w#rd', 5432, 'postgres'))
        self.assertEqual(db['HOST'], 'aws-0-ap-south-1.pooler.supabase.com')
        self.assertEqual(db['OPTIONS']['sslmode'], 'require')

    def test_waits_for_the_password(self):
        direct = 'postgresql://postgres:[YOUR-DATABASE-PASSWORD]@db.abc.supabase.co:5432/postgres'
        self.assertEqual([is_ready(''), is_ready(direct), is_ready(direct, 'x')], [False, False, True])
        self.assertEqual(supabase(direct, 'x')['HOST'], 'db.abc.supabase.co')

    def test_password_inside_the_address(self):
        self.assertEqual(supabase(URL.replace('[YOUR-PASSWORD]', 'a%40b'))['PASSWORD'], 'a@b')

    def test_missing_password_or_wrong_address_is_refused(self):
        for url in (URL, 'https://abc.supabase.co'):
            with self.assertRaises(ValueError):
                supabase(url)

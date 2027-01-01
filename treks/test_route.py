import json
import re
from io import BytesIO, StringIO

from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase

from . import route
from .models import ItineraryDay, ItineraryImage, TrekkingLocation, TrekPackage

GPX = b'<gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg><trkpt lat="28.0" lon="84.0"/><trkpt lat="28.05" lon="84.06"/><trkpt lat="28.1" lon="84.1"/></trkseg></trk></gpx>'


class RouteCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_treks', stdout=StringIO())
        cls.boss = User.objects.create_superuser('boss')
        cls.trek = TrekPackage.objects.get(name='Ghorepani Poon Hill')  # four days
        cls.a, cls.b = [TrekkingLocation.objects.create(package=cls.trek, name=name, latitude=lat, longitude=lon, altitude_m=2000, description=f'About {name}')
                        for name, lat, lon in (('Alpha', '28.0', '84.0'), ('Beta', '28.1', '84.1'))]
        cls.days = list(cls.trek.days.all())

    def put(self, number, place, **more):
        ItineraryDay.objects.filter(pk=self.days[number - 1].pk).update(location=place, **more)

    def page(self):
        return self.client.get(f'/treks/{self.trek.pk}/')

    def data(self):
        return json.loads(re.search(r'<script id="route-data" type="application/json">(.*?)</script>', self.page().content.decode())[1])


class PageTests(RouteCase):
    def test_without_places_the_old_list_stays(self):
        page = self.page()
        self.assertNotContains(page, 'route-map')
        self.assertContains(page, 'Day 1: Pokhara to Ulleri')

    def test_days_markers_and_photos(self):
        for n in range(3):
            ItineraryImage.objects.create(location=self.b, image=f'itinerary/{n}.jpg', description=f'View {n}', credit='Ana')
        self.put(1, self.b, starts_from=self.a, distance_km='7.5', walking_hours='3 to 4')
        self.put(2, self.b)
        page = self.page()
        for text in ('7.5 km', '3 to 4 hours', '2,000 m', 'About Beta', 'id="day-1"', 'id="day-2"', 'data-key="day-2"', f'id="place-{self.a.pk}"', 'View 2', 'Day 3: Poon Hill to Tadapani'):
            self.assertContains(page, text)
        data = self.data()
        self.assertEqual({p['name']: (p['days'], p['start'], p['end']) for p in data['places']}, {'Alpha': ([], True, False), 'Beta': ([1, 2], False, True)})
        self.assertEqual(data['lines'], [{'day': 1, 'by': 'walk', 'points': [[28.0, 84.0], [28.1, 84.1]]}])
        stops = page.context['route']['stops']
        self.assertEqual([s['photos'][0].description for s in stops], ['View 0', 'View 1'])

    def test_saved_trail_is_dropped_when_a_place_moves(self):
        trail = [['walk', [[28.0, 84.0], [28.07, 84.02], [28.1, 84.1]]]]
        self.put(1, self.b, starts_from=self.a, trail=trail)
        self.assertEqual(self.data()['lines'][0]['points'], trail[0][1])
        TrekkingLocation.objects.filter(pk=self.b.pk).update(latitude='28.3')
        self.assertEqual(self.data()['lines'][0]['points'], [[28.0, 84.0], [28.3, 84.1]])

    def test_names_cannot_break_out_of_the_map_data(self):
        TrekkingLocation.objects.filter(pk=self.b.pk).update(name='</script><script>alert(1)')
        self.put(1, self.b)
        self.assertNotContains(self.page(), '<script>alert(1)')

    def test_starter_routes(self):
        for _ in range(2):  # running it again changes nothing
            call_command('seed_routes', stdout=StringIO())
        for trek in TrekPackage.objects.exclude(pk=self.trek.pk):
            found = route.build(trek)
            self.assertEqual(len(found['stops']), trek.duration_days, trek.name)
            self.assertTrue(found['start'], trek.name)
            for day in trek.days.select_related('location', 'starts_from'):
                self.assertEqual(day.location.package_id, trek.pk)
                if day.trail:
                    self.assertIs(route.lines(day, route.point(day.starts_from) if day.starts_from else None), day.trail, f'{trek} {day}')
        self.assertEqual(self.trek.places.count(), 2)  # already had places
        everest = TrekPackage.objects.get(name='Everest Base Camp')
        everest.places.all().delete()
        ItineraryDay.objects.filter(package=everest, day=1).update(title='My own day')
        call_command('seed_routes', stdout=StringIO())
        self.assertIsNone(everest.days.get(day=1).location)


class TrailTests(TestCase):
    def test_gpx(self):
        def read(data):
            return route.read_gpx(SimpleUploadedFile('a.gpx', data))
        self.assertEqual(read(GPX), [[28.0, 84.0], [28.05, 84.06], [28.1, 84.1]])
        for bad in (b'hello', b'<gpx></gpx>', GPX.replace(b'28.0"', b'128.0"'), GPX.replace(b'lat="28.0"', b'')):
            with self.assertRaises(ValueError):
                read(bad)

    def test_simplify_keeps_the_shape(self):
        straight = [[28 + n / 1000, 84.0] for n in range(50)]
        self.assertEqual(len(route.simplify(straight)), 2)
        self.assertEqual(len(route.simplify([[28, 84], [28.01, 84.01], [28, 84.02]])), 3)


class AdminTests(RouteCase):
    def setUp(self):
        self.client.force_login(self.boss)
        self.url = f'/admin/treks/trekpackage/{self.trek.pk}/change/'

    def form(self, **changes):
        """Everything the admin page would send back."""
        page, data = self.client.get(self.url), {}
        for form in [page.context['adminform'].form, *[f for s in page.context['inline_admin_formsets'] for f in [s.formset.management_form, *s.formset.initial_forms]]]:
            for field in form:
                value = field.value()
                if value is not None and value is not False and field.name not in ('trail_file', 'image'):
                    data[field.html_name] = value
        for key in [k for k in data if k.endswith('TOTAL_FORMS')]:
            data[key] = data[key.replace('TOTAL', 'INITIAL')]
        return {**data, **changes}

    def test_days_can_swap_and_be_deleted(self):
        names = list(self.trek.days.values_list('title', flat=True))
        self.assertEqual(self.client.post(self.url, self.form(**{'days-0-day': 2, 'days-1-day': 1})).status_code, 302)
        self.assertEqual(list(self.trek.days.values_list('title', flat=True)), [names[1], names[0], *names[2:]])
        self.assertEqual(self.client.post(self.url, self.form(**{'days-1-DELETE': 'on', 'days-2-day': 2, 'days-3-day': 3})).status_code, 302)
        self.assertEqual(list(self.trek.days.values_list('day', 'title')), [(1, names[1]), (2, names[2]), (3, names[3])])

    def test_same_day_twice_is_refused(self):
        self.assertContains(self.client.post(self.url, self.form(**{'days-0-day': 2})), 'already has this day number')
        self.assertEqual(list(self.trek.days.values_list('day', flat=True)), [1, 2, 3, 4])

    def test_only_this_treks_places_and_a_trail_file(self):
        other = TrekkingLocation.objects.create(package=TrekPackage.objects.get(name='Mardi Himal'), name='Elsewhere', latitude=28, longitude=84)
        self.assertNotContains(self.client.get(self.url), 'Elsewhere')
        self.assertContains(self.client.post(self.url, self.form(**{'days-0-location': other.pk})), 'Select a valid choice')
        sent = self.form(**{'days-0-location': self.b.pk, 'days-0-starts_from': self.a.pk, 'days-0-trail_file': BytesIO(GPX)})
        self.assertEqual(self.client.post(self.url, sent).status_code, 302)
        self.assertEqual(self.data()['lines'][0]['points'][1], [28.05, 84.06])
        self.assertContains(self.client.post(self.url, self.form(**{'days-0-trail_file': BytesIO(b'no')})), 'not a GPX file')

    def test_place_page_and_role(self):
        page = self.client.get(f'/admin/treks/trekkinglocation/{self.a.pk}/change/')
        for text in ('map-position', 'map-picker.js', 'photos-2-image'):
            self.assertContains(page, text)
        self.assertContains(self.client.get('/admin/treks/trekkinglocation/'), 'Passed on the way')
        call_command('setup_roles', stdout=StringIO())
        codes = set(Group.objects.get(name='Trek coordinator').permissions.values_list('codename', flat=True))
        self.assertLessEqual({'add_trekkinglocation', 'delete_itineraryimage', 'change_itineraryday'}, codes)

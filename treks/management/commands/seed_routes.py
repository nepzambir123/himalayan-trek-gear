import json
from pathlib import Path

from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand
from django.db import transaction

from treks.models import ItineraryDay, ItineraryImage, TrekkingLocation, TrekPackage

DATA = Path(__file__).resolve().parents[2] / 'data' / 'routes.json'


class Command(BaseCommand):
    help = 'Put the starter treks on the route map. A trek that already has places is left alone, and so are days you renamed.'

    @transaction.atomic
    def handle(self, *args, **options):
        data = json.loads(DATA.read_text(encoding='utf-8'))
        for name, plan in data['treks'].items():
            trek = TrekPackage.objects.filter(name=name).first()
            if not trek or trek.places.exists():
                continue
            places = {}
            for place in plan['places']:
                info = data['places'][place]
                places[place] = TrekkingLocation.objects.create(
                    package=trek, name=place, latitude=info['lat'], longitude=info['lon'], altitude_m=info['height'],
                    description=info['about'], accommodation=info['sleep'])
                ItineraryImage.objects.bulk_create([
                    ItineraryImage(location=places[place], image=x['file'], description=x['description'], credit=x['credit'], source=x['source'], order=n)
                    for n, x in enumerate(info['photos'], 1) if default_storage.exists(x['file'])])
            for number, day in enumerate(plan['days'], 1):
                ItineraryDay.objects.filter(package=trek, day=number, title=day['title'], location=None).update(
                    location=places[day['place']], starts_from=places.get(day['from']), travel=day['travel'],
                    distance_km=day['km'], walking_hours=day['hours'], trail=day['trail'])
            self.stdout.write(f'{name}: {len(places)} places on the map.')
        self.stdout.write('Routes ready.')

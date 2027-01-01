from django.db import migrations

# name, icon, description
USUAL = [
    ('Professional trekking guide', 'guide', 'An experienced guide stays with you for the whole trek'),
    ('Accommodation and hotels', 'bed', 'A room every night of the trek'),
    ('Breakfast, lunch and dinner', 'food', 'Three meals on every trekking day'),
    ('Transportation', 'bus', 'Travel to the start of the trail and back'),
    ('Trekking support', 'support', 'Porters and help from our team along the way'),
    ('Necessary trekking permits', 'permit', 'We arrange the permits your route needs'),
    ('Emergency support', 'emergency', 'We help arrange care or rescue. Your insurance pays for it'),
]
OLD_INCLUDED = 'Teahouse rooms\nMeals on trekking days\nGuide and porters\nTransport listed on this page'
OLD_PERMITS = 'Permits, until confirmed'


def lines(text):
    return text.replace('\r\n', '\n').split('\n')


def add(apps, schema_editor):
    Facility, Trek = apps.get_model('treks', 'Facility'), apps.get_model('treks', 'TrekPackage')
    found = [Facility.objects.get_or_create(name=name, defaults={'icon': icon, 'description': text, 'order': n * 10})[0]
             for n, (name, icon, text) in enumerate(USUAL, 1)]
    for trek in Trek.objects.all():
        trek.facilities.add(*found)
        # Only the untouched sample text goes. The facilities now say the same thing.
        if trek.included.replace('\r\n', '\n') == OLD_INCLUDED:
            trek.included = ''
        trek.excluded = '\n'.join(x for x in lines(trek.excluded) if x.strip() != OLD_PERMITS)
        trek.save(update_fields=['included', 'excluded'])


class Migration(migrations.Migration):
    dependencies = [('treks', '0004_group_prices_and_facilities')]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]

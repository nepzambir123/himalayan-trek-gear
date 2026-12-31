from django.core.management.base import BaseCommand
from django.db import transaction

from treks.models import ItineraryDay, TrekPackage

COMMON = {
    'accommodation': 'Twin rooms in local teahouses. Rooms are simple and bathrooms are often shared.',
    'meals': 'Breakfast, lunch and dinner on trekking days. Tell us about allergies or diets when you book.',
    'guide_services': 'An English-speaking guide, with porters arranged for the group.',
    'included': 'Teahouse rooms\nMeals on trekking days\nGuide and porters\nTransport listed on this page',
    'excluded': 'Travel and rescue insurance\nInternational flights and visas\nPermits, until confirmed\nDrinks, snacks and tips',
    'is_sample': True,
}
SAFETY = ('Buy insurance that covers your highest altitude and helicopter rescue. Tell your guide early if you feel unwell. '
          'Weather and trail conditions can change the plan. Permit rules change, so check them before you travel.')
HIGH = ('Altitude sickness can affect anyone, including fit people. Headache, nausea or dizziness means stop climbing and tell your guide. '
        'If symptoms get worse, go down at once. Ask a doctor about altitude before you book. ')
ROAD = 'Shared road transport to and from the trailhead.'
FLY = 'Return flights to Lukla. Bad weather often delays them, so keep spare days.'
E, M, H = 'easy', 'moderate', 'hard'

# name, price, difficulty, transport, summary, itinerary as "title: activities"
TREKS = [
    ('Everest Base Camp', 145000, H, FLY, 'Walk through Sherpa villages to the foot of the highest mountain on Earth.', '''
Lukla to Phakding: Fly to Lukla and take a short first walk beside the Dudh Koshi.
Phakding to Namche Bazaar: Cross suspension bridges and climb to the main Sherpa town.
Rest day in Namche: Walk higher for views, then return to sleep.
Namche to Tengboche: Follow the hillside trail and visit the monastery.
Tengboche to Dingboche: Enter the high valley below Ama Dablam.
Rest day in Dingboche: Take a short climb to help your body adjust.
Dingboche to Lobuche: Pass the climbers' memorials at Thukla.
Lobuche to Base Camp: Reach Everest Base Camp and return to Gorak Shep.
Kala Patthar and Pheriche: Climb early for the Everest view, then descend.
Pheriche to Namche: Walk back down through the forest.
Namche to Lukla: Finish the trail with your team.
Fly to Kathmandu: Take a morning flight if the weather allows.'''),
    ('Annapurna Base Camp', 65000, M, ROAD, 'Climb from terraced villages into a ring of high Annapurna peaks.', '''
Pokhara to Chhomrong: Drive to the trailhead and climb through Gurung villages.
Chhomrong to Bamboo: Walk down stone steps and into the forest.
Bamboo to Deurali: Follow the narrowing Modi Khola valley.
Deurali to Base Camp: Pass Machhapuchhre Base Camp and enter the Annapurna Sanctuary.
Base Camp to Bamboo: See sunrise on the peaks, then descend.
Bamboo to Jhinu Danda: Walk to the village known for its hot springs.
Jhinu Danda to Pokhara: Take a short walk and drive back.'''),
    ('Mardi Himal', 38000, M, ROAD, 'A short ridge trek with close views of Machhapuchhre.', '''
Pokhara to Forest Camp: Drive to Kande and walk through oak and rhododendron forest.
Forest Camp to Low Camp: Climb gently to the first open views.
Low Camp to High Camp: Leave the trees and follow the ridge.
Mardi Himal viewpoint: Start before dawn, then return to High Camp.
High Camp to Pokhara: Descend to Sidhing and drive back.'''),
    ('Langtang Valley', 52000, M, ROAD, 'A quieter valley of Tamang villages, yak pastures and glaciers.', '''
Kathmandu to Syabrubesi: Drive through the hills to the trailhead.
Syabrubesi to Lama Hotel: Walk beside the river through forest.
Lama Hotel to Langtang: Climb into the open valley.
Langtang to Kyanjin Gompa: Pass mani walls and visit the monastery.
Explore Kyanjin Gompa: Climb a nearby viewpoint or rest in the village.
Kyanjin Gompa to Lama Hotel: Return down the valley.
Lama Hotel to Syabrubesi: Finish the walk.
Drive to Kathmandu: Return by road.'''),
    ('Manaslu Circuit', 125000, H, ROAD, 'A remote circuit around Manaslu over the high Larkya La pass.', '''
Kathmandu to Machha Khola: Drive to the start of the trail.
Machha Khola to Jagat: Follow the Budhi Gandaki river.
Jagat to Deng: Walk through a deep gorge.
Deng to Namrung: Climb through forest into Buddhist villages.
Namrung to Samagaun: See Manaslu above the valley.
Rest day in Samagaun: Visit the lake or monastery and adjust to the height.
Samagaun to Samdo: Take a short walk to a village near the border.
Samdo to Dharamsala: Climb slowly to the last stop before the pass.
Larkya La to Bimthang: Start before dawn and cross the pass at about 5,100 m.
Bimthang to Tilije: Descend through pine forest.
Tilije to Besisahar: Walk to Dharapani and drive down the valley.
Drive to Kathmandu: Return by road.'''),
    ('Ghorepani Poon Hill', 28000, E, ROAD, 'A short village trek with a famous sunrise over the Annapurnas.', '''
Pokhara to Ulleri: Drive to the trailhead and climb the stone steps.
Ulleri to Ghorepani: Walk through rhododendron forest.
Poon Hill to Tadapani: Climb for sunrise, then follow the forest ridge.
Tadapani to Pokhara: Walk to Ghandruk village and drive back.'''),
    ('Upper Mustang', 185000, M, 'Return flights between Pokhara and Jomsom, plus one road transfer. Wind and weather can delay flights.', 'Cross a dry, wind-carved land to the walled town of Lo Manthang.', '''
Jomsom to Kagbeni: Fly from Pokhara and walk along the Kali Gandaki.
Kagbeni to Chele: Enter Upper Mustang.
Chele to Syangboche: Cross several small passes.
Syangboche to Ghami: Walk past fields and red cliffs.
Ghami to Tsarang: Pass a long mani wall and visit the old monastery.
Tsarang to Lo Manthang: Reach the walled town.
Explore Lo Manthang: Visit monasteries and nearby villages.
Lo Manthang to Drakmar: Return by a different trail.
Drakmar to Jomsom: Drive back down the valley.
Fly to Pokhara: Take a morning flight if the weather allows.'''),
    ('Gokyo Lakes', 140000, H, FLY, 'Turquoise lakes, a huge glacier and a wide Everest view from Gokyo Ri.', '''
Lukla to Phakding: Fly to Lukla and take a short first walk.
Phakding to Namche Bazaar: Climb to the main Sherpa town.
Rest day in Namche: Walk higher for views, then return to sleep.
Namche to Dole: Leave the main Everest trail for a quieter valley.
Dole to Machhermo: Take a short day to adjust to the height.
Machhermo to Gokyo: Pass the first lakes and reach Gokyo village.
Gokyo Ri: Climb for sunrise, then rest by the lake.
Gokyo to Dole: Return down the valley.
Dole to Namche: Walk back to town.
Namche to Lukla: Finish the trail.
Fly to Kathmandu: Take a morning flight if the weather allows.'''),
]


class Command(BaseCommand):
    help = 'Add sample treks. Existing ones are never overwritten.'

    @transaction.atomic
    def handle(self, *args, **options):
        for name, price, level, transport, summary, plan in TREKS:
            days = [line.split(': ', 1) for line in plan.strip().splitlines()]
            trek, created = TrekPackage.objects.get_or_create(name=name, defaults={
                **COMMON, 'price_npr': price, 'difficulty': level, 'transportation': transport, 'summary': summary,
                'duration_days': len(days), 'safety': SAFETY if level == E else HIGH + SAFETY})
            if created:
                ItineraryDay.objects.bulk_create(
                    ItineraryDay(package=trek, day=n, title=title, activities=text)
                    for n, (title, text) in enumerate(days, 1))
        self.stdout.write('Sample treks ready.')

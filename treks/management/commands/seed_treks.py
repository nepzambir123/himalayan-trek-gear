from django.core.management.base import BaseCommand
from django.db import transaction

from treks.models import Facility, ItineraryDay, TrekPackage

COMMON = {
    'accommodation': 'Twin rooms in local teahouses. Rooms are simple and bathrooms are often shared.',
    'meals': 'Breakfast, lunch and dinner on trekking days. Tell us about allergies or diets when you book.',
    'guide_services': 'An English-speaking guide, with porters arranged for the group.',
    'excluded': 'Travel and rescue insurance\nInternational flights and visas\nDrinks, snacks and tips',
    'is_sample': True,
}
SAFETY = ('Buy insurance that covers your highest altitude and helicopter rescue. Tell your guide early if you feel unwell. '
          'Weather and trail conditions can change the plan. Permit rules change, so check them before you travel.')
HIGH = ('Altitude sickness can affect anyone, including fit people. Headache, nausea or dizziness means stop climbing and tell your guide. '
        'If symptoms get worse, go down at once. Ask a doctor about altitude before you book. ')
ROAD = 'Shared road transport to and from the trailhead.'
FLY = 'Return flights to Lukla. Bad weather often delays them, so keep spare days.'
E, M, H = 'easy', 'moderate', 'hard'
DEAR_PERMITS = ('Upper Mustang', 'Manaslu Circuit')  # each person needs a costly permit, so the group saves less

# Prices sit in the range other Nepal agencies advertised for 2026 and 2027, checked on 1 January 2027.
# name, price, difficulty, transport, summary, itinerary as "title: activities"
TREKS = [
    ('Everest Base Camp', 194000, H, FLY, 'Stand at the foot of the highest mountain on Earth, on a twelve-day trek from Lukla.', '''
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
    ('Annapurna Base Camp', 82000, M, ROAD, 'From rice terraces to a ring of giant peaks in a single week.', '''
Pokhara to Chhomrong: Drive to the trailhead and climb through Gurung villages.
Chhomrong to Bamboo: Walk down stone steps and into the forest.
Bamboo to Deurali: Follow the narrowing Modi Khola valley.
Deurali to Base Camp: Pass Machhapuchhre Base Camp and enter the Annapurna Sanctuary.
Base Camp to Bamboo: See sunrise on the peaks, then descend.
Bamboo to Jhinu Danda: Walk to the village known for its hot springs.
Jhinu Danda to Pokhara: Take a short walk and drive back.'''),
    ('Mardi Himal', 57000, M, ROAD, 'Five days, one high ridge, and the sacred peak of Machhapuchhre right in front of you.', '''
Pokhara to Forest Camp: Drive to Kande and walk through oak and rhododendron forest.
Forest Camp to Low Camp: Climb gently to the first open views.
Low Camp to High Camp: Leave the trees and follow the ridge.
Mardi Himal viewpoint: Start before dawn, then return to High Camp.
High Camp to Pokhara: Descend to Sidhing and drive back.'''),
    ('Langtang Valley', 90000, M, ROAD, 'Yak pastures, warm Tamang villages and glaciers, all a drive from Kathmandu.', '''
Kathmandu to Syabrubesi: Drive through the hills to the trailhead.
Syabrubesi to Lama Hotel: Walk beside the river through forest.
Lama Hotel to Langtang: Climb into the open valley.
Langtang to Kyanjin Gompa: Pass mani walls and visit the monastery.
Explore Kyanjin Gompa: Climb a nearby viewpoint or rest in the village.
Kyanjin Gompa to Lama Hotel: Return down the valley.
Lama Hotel to Syabrubesi: Finish the walk.
Drive to Kathmandu: Return by road.'''),
    ('Manaslu Circuit', 157000, H, ROAD, 'A wild circle around the eighth-highest mountain in the world, over a 5,106 m pass.', '''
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
    ('Ghorepani Poon Hill', 48000, E, ROAD, 'The sunrise everyone talks about, on a trek almost anyone can enjoy.', '''
Pokhara to Ulleri: Drive to the trailhead and climb the stone steps.
Ulleri to Ghorepani: Walk through rhododendron forest.
Poon Hill to Tadapani: Climb for sunrise, then follow the forest ridge.
Tadapani to Pokhara: Walk to Ghandruk village and drive back.'''),
    ('Upper Mustang', 239000, M, 'Return flights between Pokhara and Jomsom, plus one road transfer. Wind and weather can delay flights.', 'Walk through red desert cliffs to Lo Manthang, the walled town of an old kingdom.', '''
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
    ('Gokyo Lakes', 187000, H, FLY, 'Turquoise lakes, a huge glacier, and one of the widest Everest views there is.', '''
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

# Location and detailed description
MORE = {
    'Everest Base Camp': ('Khumbu, Solukhumbu',
        'This is the walk most trekkers dream about. Swing bridges carry you over the Dudh Koshi to Namche Bazaar, monks chant at Tengboche, and the trees give way to ice. Two rest days let your body catch up with the height. Then comes Base Camp itself, and a cold dawn climb to Kala Patthar, where Everest catches the first light above the Khumbu Glacier.'),
    'Annapurna Base Camp': ('Annapurna region, Kaski',
        'You start among terraced fields and Gurung villages. By day four you are standing in the Annapurna Sanctuary, a natural bowl with snow peaks on every side. Wait for sunrise, when the light slides down Annapurna South and turns the whole bowl gold. On the way home, the hot springs at Jhinu Danda are there for tired legs.'),
    'Mardi Himal': ('Annapurna region, Kaski',
        'Short on time but not on ambition? Mardi Himal climbs through mossy rhododendron forest and out onto an open ridge above the clouds. Machhapuchhre, the sacred Fishtail, stays ahead of you almost all the way, and the viewpoint at dawn feels close enough to touch it.'),
    'Langtang Valley': ('Langtang, Rasuwa',
        'No mountain flight, just a drive from Kathmandu and a river to follow. Forest opens onto yak pasture, prayer walls line the path, and Kyanjin Gompa waits at the top of the valley with glaciers all around. Langtang village was rebuilt after the 2015 earthquake, and every night you stay helps the families who live here.'),
    'Manaslu Circuit': ('Manaslu region, Gorkha',
        'For trekkers who want the Himalaya with fewer people in it. The trail follows the deep Budhi Gandaki gorge into Buddhist villages near the Tibetan border, with Manaslu rising above them. The big day is the Larkya La. You set out in the dark, cross the snowy pass, and drop into a valley of ice and pine.'),
    'Ghorepani Poon Hill': ('Annapurna region, Myagdi',
        'A perfect first trek. Stone steps and rhododendron forest lead between friendly villages, and the days are short. Before dawn on day three you climb Poon Hill with a torch and a warm jacket. Then the sky turns pink, and Dhaulagiri and the Annapurnas light up one by one.'),
    'Upper Mustang': ('Mustang',
        'This does not look like the Nepal on postcards. Mustang is high desert on the edge of Tibet, with red cliffs, caves cut into the rock and monasteries painted centuries ago. At the end of the trail stands Lo Manthang, once the capital of its own kingdom and still wrapped in its old walls. The mountains block most of the rain, so you can come in summer too.'),
    'Gokyo Lakes': ('Khumbu, Solukhumbu',
        'Leave the busy Everest trail after Namche and the valley goes quiet. A chain of turquoise lakes leads you up beside the Ngozumpa, the longest glacier in Nepal. Climb Gokyo Ri for the reward: Everest, Lhotse, Makalu and Cho Oyu in one sweep, with the lakes shining below.'),
}


class Command(BaseCommand):
    help = 'Add sample treks. Existing ones are never overwritten. Sample treks from before group prices get the new details.'

    @transaction.atomic
    def handle(self, *args, **options):
        for name, price, level, transport, summary, plan in TREKS:
            days = [line.split(': ', 1) for line in plan.strip().splitlines()]
            trek, created = TrekPackage.objects.get_or_create(name=name, defaults={
                **COMMON, 'price_npr': price, 'difficulty': level, 'transportation': transport, 'summary': summary,
                'duration_days': len(days), 'safety': SAFETY if level == E else HIGH + SAFETY})
            if created or (trek.is_sample and not (trek.location or trek.description or trek.group_price_npr)):
                trek.location, trek.description = MORE[name]
                trek.group_price_npr = round(trek.price_npr * trek.group_size * (.9 if name in DEAR_PERMITS else .85) / 1000) * 1000 or trek.price_npr  # less than ten single places
                trek.save()
            if created:
                trek.facilities.set(Facility.objects.all())
                ItineraryDay.objects.bulk_create(
                    ItineraryDay(package=trek, day=n, title=title, activities=text)
                    for n, (title, text) in enumerate(days, 1))
        self.stdout.write('Sample treks ready.')

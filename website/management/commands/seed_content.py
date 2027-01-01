"""Starter text and photos for the destinations, gallery, About Us, questions and blog. Staff edit them in the admin."""
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand
from django.db import transaction

from treks.models import Destination, TrekPackage
from website.models import AboutPage, Faq, GalleryPhoto, Post

SPRING_AUTUMN = 'March to May, and October to November'
# name, slug, summary, description, best season, getting there, the trek whose photo it borrows, its treks
DESTINATIONS = [
    ('Everest Region', 'everest', 'Home of the Sherpa people, and of the highest mountain on Earth.',
     'Everything here leads upward. Trails climb from pine forest to glacier, through the market town of Namche Bazaar and past the monastery at Tengboche. Then you choose: Everest Base Camp, or the quieter turquoise lakes of Gokyo. The air is thin, so we keep the days short and build rest into every plan.',
     SPRING_AUTUMN, 'Most trekkers fly to Lukla. Flights depend on the weather, so keep spare days before your flight home.', 'Everest Base Camp', ['Everest Base Camp', 'Gokyo Lakes']),
    ('Annapurna Region', 'annapurna', 'Flower forests, friendly villages and mountains that fill the sky.',
     'If this is your first trek, start here. The hills above Pokhara offer a four-day sunrise walk, a ridge in the clouds and a week-long journey into the Annapurna Sanctuary. Gurung and Magar villages line the lower trails, so a hot meal is never far away.',
     SPRING_AUTUMN, 'Travel to Pokhara, then drive to the start of the trail.', 'Annapurna Base Camp', ['Annapurna Base Camp', 'Mardi Himal', 'Ghorepani Poon Hill']),
    ('Langtang', 'langtang', 'Big mountains and warm Tamang villages, close to Kathmandu.',
     'Langtang proves you do not need a flight to reach the high Himalaya. Drive from Kathmandu, follow the river up through the forest, and step out into open yak pasture. Kyanjin Gompa sits at the head of the valley, with snow peaks all around it.',
     SPRING_AUTUMN, 'Drive from Kathmandu to Syabrubesi.', 'Langtang Valley', ['Langtang Valley']),
    ('Manaslu', 'manaslu', 'The quiet giant: a remote circuit around the eighth-highest mountain.',
     'Fewer people walk here than around Everest or Annapurna, and that is the point. The trail threads the Budhi Gandaki gorge, reaches Buddhist villages near Tibet and crosses the snowy Larkya La. You need good fitness and good weather, and you will remember the pass for the rest of your life.',
     SPRING_AUTUMN, 'Drive from Kathmandu to Machha Khola.', 'Manaslu Circuit', ['Manaslu Circuit']),
    ('Mustang', 'mustang', 'Red cliffs, secret caves and a walled town at the edge of Tibet.',
     'Behind the main Himalayan range the rain stops and the colours begin. Mustang is a land of red and gold cliffs, wind and wide sky, where the old kingdom of Lo lives on in its walls and monasteries. It stays fairly dry in the monsoon, so it is a fine choice for a summer trek.',
     'March to November', 'Fly or drive from Pokhara to Jomsom. Strong winds can delay flights.', 'Upper Mustang', ['Upper Mustang']),
]
# trek: highest point in metres, best season, place of the forecast, latitude, longitude
PLACES = {
    'Everest Base Camp': (5545, SPRING_AUTUMN, 'Everest Base Camp', '28.0043', '86.8570'),
    'Annapurna Base Camp': (4130, SPRING_AUTUMN, 'Annapurna Base Camp', '28.5308', '83.8780'),
    'Mardi Himal': (4500, SPRING_AUTUMN, 'Mardi Himal ridge', '28.4600', '83.9100'),
    'Langtang Valley': (3870, SPRING_AUTUMN, 'Kyanjin Gompa', '28.2116', '85.5680'),
    'Manaslu Circuit': (5106, SPRING_AUTUMN, 'Samagaun', '28.5880', '84.6440'),
    'Ghorepani Poon Hill': (3210, 'October to May', 'Poon Hill', '28.4002', '83.6899'),
    'Upper Mustang': (None, 'March to November', 'Lo Manthang', '29.1833', '83.9667'),
    'Gokyo Lakes': (5357, SPRING_AUTUMN, 'Gokyo', '27.9540', '86.6940'),
}
COMMONS = 'https://commons.wikimedia.org/wiki/File:'
# file, title, description, category, credit, page
PHOTOS = [
    ('everest-himalayas', 'Mount Everest', 'Snow blowing from the dark summit of Everest', 'mountains', 'Vyacheslav Argenberg, CC BY 4.0', 'Everest,_Himalayas.jpg'),
    ('footbridge-crossing', 'Crossing a footbridge', 'Two trekkers with backpacks step onto a footbridge over a rocky river', 'groups', 'Steve Hicks, CC BY 2.0', 'One_of_many_footbridges_along_the_trail,_Nepal,_trek.jpg'),
    ('snow-camp', 'Camp in fresh snow', 'Orange dome tents standing in snow below a rocky peak', 'camping', 'Owngchu1, CC BY-SA 4.0', 'Base_camp.jpg'),
    ('suspension-bridge', 'Suspension bridge', 'View along a steel suspension bridge towards the forest', 'trails', 'Bijaya2043, CC BY-SA 4.0', 'Suspension_Bridge-IMG_1581.jpg'),
    ('island-peak-climb', 'Climbing Island Peak', 'A climber on a fixed rope in front of a wall of snow', 'adventure', 'McKay Savage, CC BY 2.0', 'Island_Peak_Nepal.jpg'),
    ('namche-bazaar', 'Namche Bazaar', 'Lodges with green and blue roofs on the hillside at Namche', 'experiences', 'McKay Savage, CC BY 2.0', 'Nepal_-_Sagamartha_Trek_-_029_-_Namche_(497600454).jpg'),
    ('khumbu-glacier', 'Everest, Nuptse and the Khumbu Glacier', 'Everest and Nuptse above the grey Khumbu Glacier', 'mountains', 'Vyacheslav Argenberg, CC BY 4.0', 'Everest,_Nuptse,_Khumbu_Glacier,_Nepal,_Himalayas.jpg'),
    ('porter-above-namche', 'On the trail above Namche', 'A person walks a wide dirt trail beside a stone wall', 'trails', 'McKay Savage, CC BY 2.0', 'Nepal_-_Sagamartha_Trek_-_050_-_porter_on_trail_above_Namche_(497614590).jpg'),
    ('island-peak-base-camp', 'Island Peak base camp', 'Yellow and blue tents on a stony valley floor', 'camping', 'McKay Savage, CC BY 2.0', 'Nepal_-_Island_Peak_-_001_-_Base_camp_(497785952).jpg'),
    ('cholatse-north-face', 'Cholatse', 'The steep north face of Cholatse above a brown ridge', 'mountains', 'CliveGrif, CC BY-SA 3.0', 'Cholatse_north_face.jpg'),
    ('camp-over-the-clouds', 'Morning above the clouds', 'A sea of cloud in the valley with snow peaks on the horizon', 'experiences', 'Lori Branham, CC BY 2.0', 'Camp_over_the_clouds.jpg'),
    ('jorsale-village', 'Jorsale', 'A white river running past the lodges of Jorsale', 'trails', 'Dario Severi, CC BY-SA 4.0', 'JorsaleNepal.jpg'),
    ('nearly-at-namche', 'Nearly at Namche', 'Terraced fields and blue roofs among pine trees', 'experiences', 'Lenny K Photography, CC BY 2.0', 'Nearly_at_Namche_(36303859956).jpg'),
    ('imja-tse-and-makalu', 'Imja Tse and Makalu', 'Imja Tse in front of Makalu, seen from Chhukung Ri', 'mountains', 'Gerd Eichmann, CC BY-SA 4.0', 'Chhukung_Ri-158-Imja_Tse-Makalu-2007-gje.jpg'),
]
ABOUT = {
    'title': 'About Himalayan Trek Gear',
    'body': 'The Himalayas change people. Our job is to help you get there, well prepared and with the right boots on.\n\n'
            'We are a small team in Kalanki, Kathmandu. We arrange treks across Nepal and sell the gear to go with them. Some people arrive with a dream and no boots. Others have the boots and no idea where to walk. We love helping both.\n\nYou will find every price, daily plan and inclusion on this website, so you can take your time and decide before you call. And when you do call or send a WhatsApp, you talk to us directly.',
    'mission': 'To turn “one day” into a date on your calendar, with clear prices, honest advice and gear that is ready for the trail.',
    'vision': 'A Himalaya that everyone can walk in safely, and where every trek does some good for the villages along the way.',
}
FAQS = [
    ('Do I pay when I send a booking request?', 'No. We check the date first and contact you to confirm. Your booking page then shows the advance to pay.'),
    ('What is the difference between the per-person and group price?', 'The per-person price is multiplied by the number of trekkers. The group price is one fixed amount for the whole group, whatever its size within the limits shown. The price calculator shows which costs less.'),
    ('Can I trek without experience?', 'Yes, if you choose an easier route. Look for treks marked Easy, and walk regularly in the weeks before you travel.'),
    ('Do I need travel insurance?', 'Yes. Buy insurance that covers your highest altitude and helicopter rescue.'),
    ('Which permits do I need?', 'Every trek needs a national park or conservation area permit. Manaslu and Upper Mustang also need a restricted area permit, arranged through a registered trekking agency. Fees and rules change, so we check them with you before you travel. Your package includes the permits.'),
    ('Do I need a guide?', 'Yes for restricted areas such as Manaslu and Upper Mustang, and most other routes ask for a licensed guide too. All our treks include one.'),
    ('How much is delivery for trekking gear?', 'Choose your delivery area at checkout and the fee is added to your total before you order.'),
    ('How can I pay for an order?', 'Cash on Delivery is available. Other ways to pay show at checkout when they are switched on.'),
]
# title, slug, category, summary, photo (file, description, credit), text
POSTS = [
    ('How to choose your first trek in Nepal', 'choose-your-first-trek', 'treks', 'Three questions that narrow the list: how many days, how high and how you get there.',
     ('gallery/footbridge-crossing.jpg', 'Two trekkers step onto a footbridge', 'Steve Hicks, CC BY 2.0'),
     'Start with your days\n\nCount the days you have in Nepal, then take off at least two for travel and delays. Ghorepani Poon Hill fits into four walking days. Mardi Himal takes about five. Everest Base Camp needs about twelve, before any spare days for the Lukla flight.\n\n'
     'Think about height\n\nAbove about 2,500 metres some people start to feel the altitude, however fit they are. If you have never slept that high, a lower trek is a kinder start. On higher routes, choose a plan with rest days.\n\n'
     'Ask how you reach the trail\n\nLangtang and the Annapurna treks start by road. Everest treks usually start with a flight to Lukla, and bad weather often delays it. If your flight home cannot move, a road trek is the safer choice.\n\n'
     'Then pick the view\n\nPoon Hill gives you a wide sunrise over Dhaulagiri and the Annapurnas. Mardi Himal follows an open ridge close to Machhapuchhre. Langtang takes you into a valley with glaciers at its head.'),
    ('What to pack for a teahouse trek', 'what-to-pack-for-a-teahouse-trek', 'gear', 'A short list for lodge-to-lodge treks, and what you can leave at home.',
     ('gallery/namche-bazaar.jpg', 'Lodges on the hillside at Namche Bazaar', 'McKay Savage, CC BY 2.0'),
     'On a teahouse trek you sleep and eat in lodges, so you do not need a tent or a stove. Keep the bag light, because you or a porter will carry it every day.\n\n'
     'On your feet\n\nBoots or shoes you have already walked in, two or three pairs of hiking socks and light shoes for the evening. New boots on day one are the most common cause of blisters.\n\n'
     'On your body\n\nA quick-dry shirt, a warm middle layer, a windproof shell and an insulated jacket for the evenings. Add a hat, gloves and sunglasses, even in spring.\n\n'
     'For the night\n\nA sleeping bag. Lodges lend blankets, but rooms are not heated and nights are cold above 3,000 metres.\n\n'
     'Small things that matter\n\nA head torch, sun cream, a refillable bottle with a way to treat water, a power bank, cash in rupees and your own medicines.\n\n'
     'Leave at home\n\nCotton jeans, heavy towels and more than one spare outfit.'),
    ('Altitude: what every trekker should know', 'altitude-basics', 'prepare', 'The early signs of altitude sickness and the one rule that matters most.',
     ('gallery/khumbu-glacier.jpg', 'Everest and Nuptse above the Khumbu Glacier', 'Vyacheslav Argenberg, CC BY 4.0'),
     'Altitude sickness can affect anyone above about 2,500 metres. Being young or fit does not protect you.\n\n'
     'Know the early signs\n\nHeadache, nausea, tiredness, dizziness and poor sleep. If you have a headache and one other sign at altitude, treat it as altitude sickness until you know better.\n\n'
     'The rule\n\nIf you feel unwell, do not go higher. Tell your guide. If the signs get worse while you rest, go down at once, even at night. Confusion, clumsy walking or breathlessness at rest is an emergency.\n\n'
     'Help your body adjust\n\nAbove 3,000 metres, sleep only about 300 to 500 metres higher than the night before, and take a rest day every three or four days. Drink enough water, eat well and avoid alcohol.\n\n'
     'Before you travel\n\nTalk to a doctor about your health and about medicine for altitude. This article is general information and does not replace medical advice.'),
]


class Command(BaseCommand):
    help = 'Add starter destinations, photos and text. Anything that already exists is left alone.'

    @transaction.atomic
    def handle(self, *args, **options):
        for n, (name, slug, summary, text, season, travel, cover, treks) in enumerate(DESTINATIONS, 1):
            from_trek = TrekPackage.objects.filter(name=cover).first()
            place, new = Destination.objects.get_or_create(slug=slug, defaults={
                'name': name, 'summary': summary, 'description': text, 'best_season': season, 'getting_there': travel, 'order': n * 10,
                **({'image': from_trek.image.name, 'image_description': from_trek.image_description, 'image_credit': from_trek.image_credit} if from_trek else {})})
            if new:
                TrekPackage.objects.filter(name__in=treks, destination=None).update(destination=place)
        for name, (top, season, place, latitude, longitude) in PLACES.items():
            TrekPackage.objects.filter(name=name, weather_place='', latitude=None, best_season='').update(
                highest_point_m=top, best_season=season, weather_place=place, latitude=latitude, longitude=longitude)
        if not GalleryPhoto.objects.exists():
            GalleryPhoto.objects.bulk_create([
                GalleryPhoto(image=f'gallery/{file}.jpg', title=title, description=about, category=category, credit=credit, source=COMMONS + page, order=n * 10)
                for n, (file, title, about, category, credit, page) in enumerate(PHOTOS, 1) if default_storage.exists(f'gallery/{file}.jpg')])
        if not AboutPage.objects.exists():
            AboutPage.objects.create(**ABOUT)
        if not Faq.objects.exists():
            Faq.objects.bulk_create([Faq(question=q, answer=a, order=n * 10) for n, (q, a) in enumerate(FAQS, 1)])
        if not Post.objects.exists():
            for title, slug, category, summary, (image, about, credit), text in POSTS:
                shown = {'image': image, 'image_description': about, 'credit': credit} if default_storage.exists(image) else {}
                Post.objects.create(title=title, slug=slug, category=category, summary=summary, body=text, published=True, **shown)
        self.stdout.write('Starter content ready. Please read it in the admin and make it yours.')

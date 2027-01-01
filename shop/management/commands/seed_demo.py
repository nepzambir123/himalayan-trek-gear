from django.core.management.base import BaseCommand

from shop.models import Category, DeliveryArea, Product, ShopInfo

CATEGORIES = ['Trekking Shoes', 'Backpacks', 'Sleeping Bags', 'Camping Tents', 'Jackets',
              'Hiking Pants', 'Camping Equipment', 'Trekking Accessories', 'Climbing Equipment']
PRODUCTS = [
    ('Trekking Shoes', 'Ridge Mid Trekking Shoes', 'Steady feet on a thousand stone steps.', 7500, 12),
    ('Backpacks', 'Trail 45L Backpack', 'Carry a whole teahouse trek and still walk tall.', 6800, 10),
    ('Sleeping Bags', 'Teahouse Sleeping Bag', 'Your own warm corner on a cold mountain night.', 9200, 8),
    ('Camping Tents', 'Two-Person Camp Tent', 'A two-person home with a mountain view.', 16500, 4),
    ('Jackets', 'Windproof Shell Jacket', 'When the wind finds you on the pass, be ready.', 5900, 15),
    ('Trekking Accessories', 'Folding Trekking Poles', 'Your knees will thank you on the way down.', 2800, 0),
]
MORE = [
    ('Hiking Pants', 'Quick-Dry Hiking Pants', 'Rain shower? Dry again before the next village.', 3200, 20),
    ('Camping Equipment', 'Compact Camp Stove', 'Hot tea and noodles, wherever you stop.', 2400, 9),
    ('Climbing Equipment', 'Climbing Helmet', 'A snug, light fit for rock, ice and early starts.', 5400, 6),
]

# name: (full description, sizes, colours)
EXTRA = {
    'Ridge Mid Trekking Shoes': ('Mid-height ankle support and a deep-lug sole that bites into stone, mud and loose trail. Wear them on short walks first so they soften before your trek.', '39, 40, 41, 42, 43, 44', 'Brown, Charcoal'),
    'Trail 45L Backpack': ('A padded hip belt takes the weight off your shoulders, and a rain cover hides in the base for sudden showers. There are side pockets for bottles and a separate space for your sleeping bag.', '', 'Green, Black'),
    'Teahouse Sleeping Bag': ('Use it under lodge blankets on cold nights. It packs into its own sack and has a full-length zip.', '', 'Green'),
    'Two-Person Camp Tent': ('Double walls, two doors, and a covered porch for muddy boots. Colour-marked poles make it simple to pitch. Pegs, guy lines and a carry bag are in the pack.', '', ''),
    'Windproof Shell Jacket': ('A light shell to wear over warm layers. It has an adjustable hood, two zip pockets and folds small.', 'S, M, L, XL', 'Green, Charcoal'),
    'Folding Trekking Poles': ('A pair of adjustable poles with wrist straps and rubber tips. Fold them to fit inside a backpack.', '', ''),
    'Quick-Dry Hiking Pants': ('Quick-drying stretch fabric that moves with you on steep steps, plus a zip pocket for your phone or permits.', 'S, M, L, XL', 'Charcoal, Khaki'),
    'Compact Camp Stove': ('A small burner that folds to fit inside a cooking pot. Gas is not included. Use it outdoors only, on level ground.', '', ''),
    'Climbing Helmet': ('Turn the dial at the back to fit, and clip your headlamp on for a dawn start. Replace the helmet after any hard knock.', 'S-M, L-XL', 'White, Green'),
}


class Command(BaseCommand):
    help = 'Add sample products. Existing ones are never overwritten.'

    def handle(self, *args, **options):
        cats = {name: Category.objects.get_or_create(name=name)[0] for name in CATEGORIES}
        for cat, name, text, price, stock in PRODUCTS + MORE:
            details, sizes, colours = EXTRA[name]
            Product.objects.get_or_create(name=name, defaults={
                'details': details, 'sizes': sizes, 'colours': colours,
                'category': cats[cat], 'description': text, 'price_npr': price,
                'stock': stock, 'featured': (cat, name, text, price, stock) in PRODUCTS})
        for name, fee in (('Inside Kathmandu Valley', 150), ('Outside Kathmandu Valley', 200)):
            DeliveryArea.objects.get_or_create(name=name, defaults={'fee_npr': fee})
        if not ShopInfo.objects.exists():
            ShopInfo.objects.create(phone='01-0000000', email='hello@example.com', address='Sample Street, Thamel, Kathmandu',
                                    hours='Open Sunday to Friday, 10 am to 6 pm', is_sample=True)
        self.stdout.write('Sample products ready.')

from django.core.management.base import BaseCommand

from shop.models import Category, DeliveryArea, Product, ShopInfo

CATEGORIES = ['Trekking Shoes', 'Hiking Backpacks', 'Sleeping Bags', 'Tents', 'Trekking Jackets',
              'Hiking Pants', 'Camping Equipment', 'Trekking Accessories', 'Climbing Equipment']
PRODUCTS = [
    ('Trekking Shoes', 'Ridge Mid Trekking Shoes', 'Ankle support and a deep-lug sole for stone steps.', 7500, 12),
    ('Hiking Backpacks', 'Trail 45L Backpack', 'Padded hip belt and a rain cover in the base.', 6800, 10),
    ('Sleeping Bags', 'Teahouse Sleeping Bag', 'A warm, packable layer for cold lodge nights.', 9200, 8),
    ('Tents', 'Two-Person Camp Tent', 'Double-wall tent with a sheltered porch.', 16500, 4),
    ('Trekking Jackets', 'Windproof Shell Jacket', 'A light outer layer for exposed passes.', 5900, 15),
    ('Trekking Accessories', 'Folding Trekking Poles', 'A pair of adjustable poles for long descents.', 2800, 0),
]
MORE = [
    ('Hiking Pants', 'Quick-Dry Hiking Pants', 'Stretch fabric that dries fast after rain.', 3200, 20),
    ('Camping Equipment', 'Compact Camp Stove', 'A folding burner for quick tea and noodles.', 2400, 9),
    ('Climbing Equipment', 'Climbing Helmet', 'An adjustable helmet with headlamp clips.', 5400, 6),
]

# name: (full description, sizes, colours)
EXTRA = {
    'Ridge Mid Trekking Shoes': ('Mid-height shoes for village trails and stone steps. Wear them on short walks first so they soften before your trek.', '39, 40, 41, 42, 43, 44', 'Brown, Charcoal'),
    'Trail 45L Backpack': ('Room for a teahouse trek, with side pockets for bottles and a separate space for your sleeping bag.', '', 'Green, Black'),
    'Teahouse Sleeping Bag': ('Use it under lodge blankets on cold nights. It packs into its own sack and has a full-length zip.', '', 'Green'),
    'Two-Person Camp Tent': ('Two doors, a covered porch and colour-marked poles. Pegs, guy lines and a carry bag are in the pack.', '', ''),
    'Windproof Shell Jacket': ('A light shell to wear over warm layers. It has an adjustable hood, two zip pockets and folds small.', 'S, M, L, XL', 'Green, Charcoal'),
    'Folding Trekking Poles': ('Sold as a pair, with wrist straps and rubber tips. Fold them to fit inside a backpack.', '', ''),
    'Quick-Dry Hiking Pants': ('Stretch knees for climbing steps, plus a zip pocket for your phone or permits.', 'S, M, L, XL', 'Charcoal, Khaki'),
    'Compact Camp Stove': ('Folds to fit inside a cooking pot. Gas is not included. Use it outdoors only, on level ground.', '', ''),
    'Climbing Helmet': ('Turn the dial at the back to fit. Replace the helmet after any hard knock.', 'S-M, L-XL', 'White, Green'),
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

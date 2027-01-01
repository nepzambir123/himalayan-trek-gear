from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand

ALL = ('view', 'add', 'change', 'delete')


def allow(app, *models, can=ALL):
    return [(app, f'{action}_{model}') for model in models for action in can]


LOOK, WORK = ('view',), ('view', 'add', 'change')
ROLES = {
    'Shop manager': (allow('shop', 'category', 'product', 'productimage', 'offer', 'coupon', 'deliveryarea')
                     + allow('shop', 'order', 'orderitem', can=('view', 'change')) + allow('shop', 'payment', can=WORK)
                     + allow('portal', 'customer', can=('view', 'change')) + allow('shop', 'review', can=('view', 'change'))
                     + allow('website', 'contactmessage', can=('view', 'change'))),
    'Trek coordinator': (allow('treks', 'destination', 'trekpackage', 'trekimage', 'itineraryday', 'trekkinglocation', 'itineraryimage', 'facility', 'closure', 'guide', 'guideleave')
                         + allow('treks', 'booking', can=('view', 'change')) + allow('shop', 'payment', can=('view', 'add'))
                         + allow('portal', 'customer', can=LOOK) + allow('shop', 'review', can=('view', 'change'))
                         + allow('website', 'contactmessage', can=('view', 'change'))),
    'Accountant': (allow('shop', 'payment', can=WORK) + allow('shop', 'order', 'orderitem', 'coupon', can=LOOK)
                   + allow('treks', 'booking', can=LOOK) + allow('portal', 'customer', can=LOOK)),
    'Content editor': allow('website', 'banner', 'aboutpage', 'faq', 'testimonial', 'post', 'subscriber', 'teammember', 'galleryphoto')
                      + allow('website', 'contactmessage', can=('view', 'change')),
}


class Command(BaseCommand):
    help = 'Add the usual staff roles. A role that already exists is not changed, unless you add --update.'

    def add_arguments(self, parser):
        parser.add_argument('--update', action='store_true', help='Give existing roles any usual permissions they lack. Nothing is taken away.')

    def handle(self, *args, **options):
        for name, wanted in ROLES.items():
            group, new = Group.objects.get_or_create(name=name)
            if new or options['update']:
                group.permissions.add(*[Permission.objects.get(content_type__app_label=app, codename=code) for app, code in wanted])
            self.stdout.write(f"{name}: {'added' if new else 'updated' if options['update'] else 'already there'}")

import tempfile
from pathlib import Path

from django.contrib.auth.models import User
from django.core import serializers
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connections, router, transaction

from shop.models import Category, Order, Product
from treks.models import Booking, Facility, TrekPackage

SKIP = {'contenttypes.contenttype', 'auth.permission', 'sessions.session', 'admin.logentry'}  # migrate makes the first two


class Command(BaseCommand):
    help = 'Copy everything from db.sqlite3 into an empty Supabase database. db.sqlite3 is not changed.'

    def handle(self, *args, **options):
        if 'sqlite' not in connections.databases:
            raise CommandError('Add SUPABASE_DB_URL to .env.local first.')
        for model in (Product, Category, TrekPackage, Order, Booking, User):
            if model.objects.exists():
                raise CommandError(f'Supabase already has {model._meta.verbose_name_plural}. Nothing was copied.')
        models = [m for m in serializers.sort_dependencies([(a, None) for a in self.apps()], allow_cycles=True)
                  if m._meta.label_lower not in SKIP and not m._meta.proxy and router.allow_migrate_model('default', m)]
        rows = [row for m in models for row in m.objects.using('sqlite').order_by('pk')]
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / 'shop.json'
            file.write_text(serializers.serialize('json', rows, use_natural_foreign_keys=True), encoding='utf-8')
            with transaction.atomic():
                Facility.objects.all().delete()  # migrate adds the usual ones, and ours replace them
                call_command('loaddata', str(file), verbosity=0)
                for m in models:
                    old, new = m.objects.using('sqlite').count(), m.objects.count()
                    if old != new:
                        raise CommandError(f'{m._meta.label}: {old} in db.sqlite3 but {new} in Supabase. Nothing was copied.')
        self.stdout.write(f'Copied {len(rows)} records to Supabase.')

    def apps(self):
        from django.apps import apps
        return [a for a in apps.get_app_configs() if a.models_module]

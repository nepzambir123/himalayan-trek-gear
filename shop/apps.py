from django.apps import AppConfig
from django.db import connections
from django.db.models.signals import post_migrate


def lock_tables(sender, using, **kwargs):
    """Supabase puts public tables on the internet. Row level security with no policies closes that door.

    Django owns the tables, so the site itself still works.
    """
    connection = connections[using]
    if connection.vendor != 'postgresql':
        return
    tables = set(connection.introspection.django_table_names(only_existing=True)) | {'django_migrations'}
    with connection.cursor() as cursor:
        for table in sorted(tables):
            cursor.execute(f'ALTER TABLE {connection.ops.quote_name(table)} ENABLE ROW LEVEL SECURITY')


class ShopConfig(AppConfig):
    name = 'shop'

    def ready(self):
        post_migrate.connect(lock_tables, sender=self)

from django.conf import settings
from django.core.management.base import BaseCommand

from portal.backup import make


class Command(BaseCommand):
    help = 'Save a copy of the database in the backups folder, which Git ignores.'

    def handle(self, *args, **options):
        name, data = make()
        folder = settings.BASE_DIR / 'backups'
        folder.mkdir(exist_ok=True)
        (folder / name).write_bytes(data)
        self.stdout.write(f'Saved backups/{name}')

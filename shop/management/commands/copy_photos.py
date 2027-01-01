from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from shop.models import ProductImage
from shop.storage import BUCKET, SupabaseStorage
from shop.supabase import SupabaseError, storage
from treks.models import ItineraryImage, TrekPackage


class Command(BaseCommand):
    help = 'Copy the photos the shop uses from media/ to Supabase Storage. Safe to run again. media/ is not changed.'

    def handle(self, *args, **options):
        if not settings.SUPABASE_SECRET_KEY:
            raise CommandError('Add SUPABASE_URL and SUPABASE_SECRET_KEY to .env.local first.')
        names = [*ProductImage.objects.values_list('image', flat=True),
                 *TrekPackage.objects.exclude(image='').values_list('image', flat=True),
                 *ItineraryImage.objects.values_list('image', flat=True).distinct()]
        try:
            if BUCKET not in [b['id'] for b in storage('GET', 'bucket')]:
                storage('POST', 'bucket', {'id': BUCKET, 'name': BUCKET, 'public': True, 'file_size_limit': 6 * 1024 * 1024,
                                           'allowed_mime_types': ['image/jpeg', 'image/png', 'image/webp', 'image/gif']})
            copied = 0
            for name in names:
                file = settings.MEDIA_ROOT / name
                if file.is_file():
                    SupabaseStorage().upload(name, file.read_bytes(), replace=True)
                    copied += 1
                else:
                    self.stderr.write(f'Not in media/, skipped: {name}')
        except SupabaseError as error:
            raise CommandError(f'Supabase refused or could not be reached: {error}') from error
        self.stdout.write(f'Copied {copied} of {len(names)} photos to Supabase.')

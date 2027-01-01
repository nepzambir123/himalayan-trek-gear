from io import BytesIO
from mimetypes import guess_type
from pathlib import PurePosixPath
from urllib.parse import quote
from urllib.request import urlopen

from django.conf import settings
from django.core.files import File
from django.core.files.storage import Storage

from . import supabase

BUCKET = 'photos'  # public, so only shop and trek photos belong here


class SupabaseStorage(Storage):
    """Keeps uploaded photos in Supabase Storage."""

    def get_available_name(self, name, max_length=None):
        path = PurePosixPath(str(name).replace('\\', '/'))
        # A random ending on every name means one photo can never replace another.
        return super().get_available_name(self.get_alternative_name(str(path.with_suffix('')), path.suffix), max_length)

    def exists(self, name):
        return False

    def _save(self, name, content):
        content.seek(0)
        self.upload(name, content.read())
        return name

    def upload(self, name, data, replace=False):
        supabase.storage('POST', f'object/{BUCKET}/{quote(name)}', data, {
            'Content-Type': guess_type(name)[0] or 'application/octet-stream',
            'cache-control': 'max-age=31536000', 'x-upsert': str(replace).lower()})

    def _open(self, name, mode='rb'):
        with urlopen(self.url(name), timeout=15) as reply:
            return File(BytesIO(reply.read()), name)

    def delete(self, name):
        supabase.storage('DELETE', f'object/{BUCKET}', {'prefixes': [name]})

    def url(self, name):
        return f'{settings.SUPABASE_URL}/storage/v1/object/public/{BUCKET}/{quote(name)}'

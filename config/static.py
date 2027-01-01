from pathlib import Path

from django.contrib.staticfiles import finders
from django.contrib.staticfiles.storage import StaticFilesStorage


class VersionedStorage(StaticFilesStorage):
    """Adds the time a file changed to its address, so browsers never keep an old style sheet."""

    def url(self, name):
        address = super().url(name)
        found = finders.find(name) if name else None
        return f'{address}?v={int(Path(found).stat().st_mtime)}' if found and Path(found).is_file() else address

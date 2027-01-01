"""A copy of the whole database. Photos are not inside it: copy the media folder too."""
import sqlite3
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.db import connection
from django.utils import timezone


def make():
    """Return a file name and its contents."""
    stamp = timezone.localtime().strftime('%Y-%m-%d-%H%M')
    if connection.vendor == 'sqlite':
        if connection.in_atomic_block:
            raise RuntimeError('A backup cannot run inside a transaction.')  # SQLite would wait for ever
        connection.ensure_connection()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'copy.sqlite3'
            copy = sqlite3.connect(path)
            try:
                connection.connection.backup(copy)
            finally:
                copy.close()  # Windows cannot delete an open file
            return f'trek-gear-{stamp}.sqlite3', path.read_bytes()
    out = StringIO()
    call_command('dumpdata', natural_foreign=True, exclude=['contenttypes', 'auth.permission', 'sessions', 'portal'], stdout=out)
    return f'trek-gear-{stamp}.json', out.getvalue().encode()

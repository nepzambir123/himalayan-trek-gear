import re
import struct

from django.conf import settings
from django.core.management.base import BaseCommand

LINE = re.compile(r'^(msgid|msgstr) "(.*)"$')


def read(path):
    """English: Nepali, from a .po file with one line for each text."""
    found, key = {}, None
    for line in path.read_text(encoding='utf-8').splitlines():
        match = LINE.match(line)
        if match:
            text = match[2].replace('\\n', '\n').replace('\\"', '"')
            if match[1] == 'msgid':
                key = text
            elif text:
                found[key] = text
    return found


def pack(texts):
    """The .mo format: https://www.gnu.org/software/gettext/manual/html_node/MO-Files.html"""
    rows = sorted((a.encode(), b.encode()) for a, b in texts.items())
    start = 28 + 16 * len(rows)
    tables, body = [b'', b''], b''
    for side in (0, 1):
        for row in rows:
            tables[side] += struct.pack('<II', len(row[side]), start + len(body))
            body += row[side] + b'\0'
    return struct.pack('<7I', 0x950412DE, 0, len(rows), 28, 28 + 8 * len(rows), 0, 0) + tables[0] + tables[1] + body


class Command(BaseCommand):
    help = 'Run this after editing locale/ne/LC_MESSAGES/django.po, then restart the site. It does not need the gettext tools.'

    def handle(self, *args, **options):
        folder = settings.BASE_DIR / 'locale' / 'ne' / 'LC_MESSAGES'
        texts = read(folder / 'django.po')
        (folder / 'django.mo').write_bytes(pack(texts))
        self.stdout.write(f'{len(texts) - 1} texts ready.')

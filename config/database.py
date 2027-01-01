import re
from urllib.parse import unquote, urlsplit


PLACEHOLDER = re.compile(r'\[YOUR-[A-Z-]*PASSWORD\]')  # Supabase writes this where the password goes


def is_ready(url, password=''):
    """False while the address is empty or still waits for its password."""
    return bool(url and (password or not PLACEHOLDER.search(url)))


def supabase(url, password=''):
    """Turn the connection string from Supabase into Django settings."""
    parts = urlsplit(PLACEHOLDER.sub('', url.strip().strip('"\'')))  # the brackets are not a valid address
    password = password or unquote(parts.password or '')
    if parts.scheme not in ('postgres', 'postgresql') or not parts.hostname or not password:
        raise ValueError('Check SUPABASE_DB_URL and SUPABASE_DB_PASSWORD in .env.local')
    return {
        'ENGINE': 'django.db.backends.postgresql',
        'HOST': parts.hostname,
        'PORT': parts.port or 5432,
        'NAME': parts.path.lstrip('/') or 'postgres',
        'USER': unquote(parts.username or 'postgres'),
        'PASSWORD': password,
        'CONN_MAX_AGE': 60,
        'CONN_HEALTH_CHECKS': True,
        'DISABLE_SERVER_SIDE_CURSORS': True,  # needed by the Supabase transaction pooler
        'OPTIONS': {'sslmode': 'require', 'connect_timeout': 10},
    }

"""Small client for Supabase Auth and Storage. Keys stay on the server. See https://supabase.com/docs"""
import json
import logging
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from django.conf import settings

log = logging.getLogger(__name__)


class SupabaseError(Exception):
    def __init__(self, code='unreachable'):
        super().__init__(code)
        self.code = code


def call(method, path, key, data=None, token='', headers=None):
    """Send JSON, or bytes as they are, and return the JSON answer."""
    head = {'apikey': key, 'Content-Type': 'application/json', **(headers or {})}
    if token or key.startswith('eyJ'):  # only the older keys may also be sent as a token
        head['Authorization'] = f'Bearer {token or key}'
    body = data if data is None or isinstance(data, bytes) else json.dumps(data).encode()
    try:
        try:
            with urlopen(Request(settings.SUPABASE_URL + path, body, head, method=method), timeout=15) as reply:
                answer = json.loads(reply.read() or b'{}')
        except HTTPError as error:
            answer = json.loads(error.read() or b'{}')
            answer = answer if isinstance(answer, dict) else {}
            code = str(answer.get('error_code') or answer.get('error') or answer.get('code') or error.code)
            log.warning('Supabase %s %s refused: HTTP %s %s', method, path.partition('?')[0], error.code, code)
            raise SupabaseError(code) from error
    except (OSError, ValueError) as error:
        raise SupabaseError from error
    return answer


def auth(method, path, data, token=''):
    answer = call(method, '/auth/v1/' + path, settings.SUPABASE_PUBLISHABLE_KEY, data, token)
    if not isinstance(answer, dict):
        raise SupabaseError
    return answer


def storage(method, path, data=None, headers=None):
    return call(method, '/storage/v1/' + path, settings.SUPABASE_SECRET_KEY, data, headers=headers)

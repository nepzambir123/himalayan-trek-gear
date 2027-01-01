"""Slows down people and programs that send the same form again and again."""
import hashlib

from django import forms
from django.core.cache import cache
from django.utils.translation import gettext as _


def key_for(name, request, extra=''):
    who = f"{extra.lower()}|{request.META.get('REMOTE_ADDR')}"
    return f'{name}-{hashlib.sha256(who.encode()).hexdigest()}'


def too_many(name, request, most, seconds):
    """Counts this try. True once there were more than `most` in the time window."""
    key = key_for(name, request)
    cache.add(key, 0, seconds)
    try:
        return cache.incr(key) > most
    except ValueError:  # the window closed just now
        return False


class LimitedLogin:
    """For login forms. Five wrong passwords stop that username from that address for 15 minutes."""
    limit_name, most_tries, wait = 'login', 5, 15 * 60

    def clean(self):
        key = key_for(self.limit_name, self.request, self.cleaned_data.get('username', ''))
        if cache.get(key, 0) >= self.most_tries:
            raise forms.ValidationError(_('Too many wrong tries. Please wait 15 minutes.'))
        try:
            data = super().clean()
        except forms.ValidationError:
            cache.add(key, 0, self.wait)
            cache.incr(key)
            raise
        cache.delete(key)
        return data

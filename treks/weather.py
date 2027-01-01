"""Five-day forecast from Open-Meteo. Only the coordinates are sent. See https://open-meteo.com/en/docs"""
import json
import logging
from datetime import date
from urllib.parse import urlencode
from urllib.request import urlopen

from django.core.cache import cache
from django.utils.translation import gettext_lazy as _

API = 'https://api.open-meteo.com/v1/forecast'
HOUR = 60 * 60
# The highest WMO weather code for each description
WORDS = [(0, _('Clear')), (2, _('Partly cloudy')), (3, _('Cloudy')), (48, _('Fog')), (57, _('Drizzle')), (67, _('Rain')),
         (77, _('Snow')), (82, _('Rain showers')), (86, _('Snow showers')), (99, _('Thunderstorm'))]


def words(code):
    return next((text for top, text in WORDS if code <= top), '')


def forecast(trek):
    """A list of days, or an empty list when there is no forecast."""
    if not trek.has_weather:
        return []
    key = f'weather-{trek.latitude}-{trek.longitude}'
    days = cache.get(key)
    if days is None:
        query = urlencode({'latitude': trek.latitude, 'longitude': trek.longitude, 'timezone': 'Asia/Kathmandu', 'forecast_days': 5,
                           'daily': 'weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max'})
        try:
            with urlopen(f'{API}?{query}', timeout=6) as reply:
                d = json.loads(reply.read())['daily']
            days = [{'date': day, 'code': code, 'high': round(high), 'low': round(low), 'wet': wet} for day, code, high, low, wet in zip(
                d['time'], d['weather_code'], d['temperature_2m_max'], d['temperature_2m_min'], d['precipitation_probability_max'], strict=True)]
            cache.set(key, days, HOUR)
        except (OSError, ValueError, KeyError, TypeError):
            logging.getLogger(__name__).warning('No forecast for %s', trek)
            cache.set(key, [], 5 * 60)  # do not make every visitor wait for a service that is down
            return []
    return [{**d, 'date': date.fromisoformat(d['date']), 'words': words(d['code'])} for d in days]

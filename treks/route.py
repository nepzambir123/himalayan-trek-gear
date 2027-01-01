"""The route map on a trek page: numbered places, and the lines between them."""
from math import cos, hypot, radians
from xml.etree import ElementTree

NEAR_KM = 1.5  # a saved trail further than this from its places is out of date


def km(a, b):
    return hypot((a[0] - b[0]) * 111.2, (a[1] - b[1]) * 111.2 * cos(radians(a[0])))


def point(place):
    return [float(place.latitude), float(place.longitude)]


def simplify(points, metres=15):
    """Fewer points for the same shape (Ramer, Douglas and Peucker)."""
    keep, parts = {0, len(points) - 1}, [(0, len(points) - 1)]
    while parts:
        first, last = parts.pop()
        a, b = points[first], points[last]
        dy, dx = b[0] - a[0], (b[1] - a[1]) * cos(radians(a[0]))
        size, worst, at = dy * dy + dx * dx, 0, None
        for n in range(first + 1, last):
            y, x = points[n][0] - a[0], (points[n][1] - a[1]) * cos(radians(a[0]))
            along = max(0, min(1, (y * dy + x * dx) / size)) if size else 0
            away = hypot(y - along * dy, x - along * dx) * 111200
            if away > worst:
                worst, at = away, n
        if worst > metres:
            keep.add(at)
            parts += [(first, at), (at, last)]
    return [[round(points[n][0], 5), round(points[n][1], 5)] for n in sorted(keep)]


def read_gpx(upload):
    if upload.size > 5 * 1024 * 1024:
        raise ValueError('The file is too large. Use one under 5 MB.')
    try:
        found = [[float(p.get('lat')), float(p.get('lon'))] for p in ElementTree.parse(upload).iter() if p.tag.rsplit('}', 1)[-1] in ('trkpt', 'rtept')]
    except (ElementTree.ParseError, TypeError, ValueError):
        raise ValueError('This is not a GPX file we can read.')
    if len(found) < 2 or any(abs(a) > 90 or abs(b) > 180 for a, b in found):
        raise ValueError('There is no trail in this file.')
    return simplify(found)


def lines(day, start):
    """What to draw for one day: the saved trail if it still fits the places, or a straight line."""
    end, trail = point(day.location), day.trail
    if trail:
        points = [p for _, part in trail for p in part]
        if (not start or km(points[0], start) < NEAR_KM) and min(km(p, end) for p in points) < NEAR_KM:
            return trail
    if not start or start == end:
        return []
    return [[day.travel if day.travel in ('drive', 'fly') else 'walk', [start, end]]]


def build(trek):
    """Days and places for the page, plus the plain data for the map. None if no day has a place yet."""
    days = [d for d in trek.days.select_related('location', 'starts_from') if d.location_id]
    if not days:
        return None
    places = {p.pk: p for p in trek.places.prefetch_related('photos')}
    start_place, at, times, stops, drawn = days[0].starts_from, None, {}, [], []
    for day in days:
        place = places[day.location_id]
        start = point(day.starts_from) if day.starts_from else at
        photos, turn = list(place.photos.all()), times.get(place.pk, 0)
        turn = turn % len(photos) if photos else 0
        stops.append({'key': f'day-{day.day}', 'day': day, 'place': place, 'photos': photos[turn:] + photos[:turn]})  # a second night shows another photo first
        times[place.pk] = times.get(place.pk, 0) + 1
        drawn += [{'day': day.day, 'by': by, 'points': points} for by, points in lines(day, start)]
        at = point(place)
    passed = [{'key': f'place-{p.pk}', 'place': p, 'photos': list(p.photos.all())} for p in places.values() if p.pk not in times]
    data = [{'name': p.name, 'at': point(p), 'days': [s['day'].day for s in stops if s['place'].pk == p.pk], 'key': f'place-{p.pk}',
             'start': bool(start_place and start_place.pk == p.pk), 'end': stops[-1]['place'].pk == p.pk} for p in places.values()]
    return {'stops': stops, 'passed': passed, 'start': start_place, 'end': stops[-1]['place'], 'map': {'places': data, 'lines': drawn}}

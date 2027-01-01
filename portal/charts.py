"""Numbers ready for the chart templates. The drawing is in templates/portal/_columns.html and _bars.html."""
from shop.templatetags.money import rupees


def compact(n):
    for size, letter in ((1_000_000, 'M'), (1_000, 'K')):
        if n >= size * 10 or (letter == 'M' and n >= size):
            return f'{n / size:.1f}'.rstrip('0').rstrip('.') + letter
    return f'{n:,.0f}'


def scale(biggest):
    """A clean top for the axis and its steps: 0, 5K, 10K, 15K, 20K."""
    step, power = 1, 1
    while step * 4 < biggest:
        for n in (1, 2, 5, 10):
            step = n * power
            if step * 4 >= biggest:
                break
        power *= 10
    return step * 4, [step * n for n in range(4, -1, -1)]


def columns(points, money=True):
    """points: [(label, value)]"""
    top, ticks = scale(max([v for _, v in points] + [0]))
    every = max(1, -(-len(points) // 12))
    return {'ticks': [compact(t) for t in ticks], 'any': any(v for _, v in points), 'points': [
        {'label': label, 'text': rupees(value) if money else value,
         'height': round(max(value, 0) / top * 100, 2), 'show': n % every == 0} for n, (label, value) in enumerate(points)]}


def bars(points):
    top = max([v for _, v in points] + [1])
    return [{'label': label, 'value': value, 'width': round(value / top * 100, 2)} for label, value in points]

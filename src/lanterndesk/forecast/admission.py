"""Existing coarse-instrument deadline forecast."""
from ..film import integer
from ..histogram import anchors


DURATION = {'preview': 3, 'full': 5}


def bounds(reports, cutoff):
    _, size = anchors(reports)
    oldest = min(reports, key=lambda entry: (len(entry['bins']), entry['source']))
    value = 0
    earlier = -1
    for row in oldest['bins']:
        midpoint = (earlier + 1 + row['upper']) // 2
        if midpoint <= cutoff:
            value += row['count']
        earlier = row['upper']
    return value, value, size


def forecast(reports, cutoff):
    time = integer(cutoff, -10**9)
    low, high, size = bounds(reports, time)
    return {'cutoff': cutoff, 'certain': low, 'possible': high, 'total': size,
            'eligible': 4 * low >= 3 * size}


def support_grade(floor, ceiling, population):
    threshold = (3 * population + 3) // 4
    if floor >= threshold:
        status = 'assured'
    elif ceiling < threshold:
        status = 'out-of-range'
    else:
        status = 'need-narrower-report'
    return {'required': threshold, 'status': status}


def classify(reports, time):
    row = forecast(reports, time)
    status = support_grade(row['certain'], row['possible'], row['total'])
    return {**row, **status}

"""Deadline support derived from every compatible startup report.

Each report is an interval-censored integer-bin observation of the same
frozen population.  A row ``{upper, count}`` covers the integer grids
between the previous endpoint and ``upper``; the endpoint itself is
counted in the bin that ends at it (the first bin starts at grid 0).

All compatible reports are merged through their shared cuts.  The merged
cuts split the clock into atomic intervals whose masses are known even
when no single instrument drew a boundary inside them.  Because the site
only holds bin counts, nobody may be placed at a particular grid inside a
bin: for a cutoff that cuts through an atomic interval, the guaranteed
count contributes none of that mass while the maximum possible count may
contribute all of it.  The denominator stays the frozen population for
every cutoff and every report ordering.
"""
from ..film import integer
from ..histogram import anchors


DURATION = {'preview': 3, 'full': 5}


def support_envelope(reports, cutoff):
    """Return ``(certain, possible, population)`` for starts at or before cutoff."""
    time = integer(cutoff, -10**9)
    points, population = anchors(reports)
    certain = possible = 0
    previous_cut, previous_mass = points[0]  # the synthetic zero cut (-1, 0)
    for upper, cumulative in points[1:]:
        first = previous_cut + 1
        mass = cumulative - previous_mass
        last = upper
        if last <= time:
            # The whole atomic interval ends at or before the cutoff.
            certain += mass
            possible += mass
        elif first > time:
            # Even the earliest grid of the interval lies after the cutoff.
            pass
        else:
            # The cutoff lies inside this interval.  Its people could all
            # be on either side; no within-bin placement is assumed.
            possible += mass
        previous_cut, previous_mass = upper, cumulative
    return certain, possible, population


def bounds(reports, cutoff):
    """Lower/upper support envelope with the shared frozen denominator."""
    return support_envelope(reports, cutoff)


def forecast(reports, cutoff):
    time = integer(cutoff, -10**9)
    low, high, size = bounds(reports, time)
    return {'cutoff': time, 'certain': low, 'possible': high, 'total': size,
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

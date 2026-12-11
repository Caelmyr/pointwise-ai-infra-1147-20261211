"""Per-instrument startup reports and consistency checks."""
from ..film import LabError, integer, key, object_keys


def snapshot(raw):
    object_keys(raw, {'lot', 'source', 'count', 'bins'})
    count = integer(raw['count'], 1)
    earlier = -1
    bins = []
    if not isinstance(raw['bins'], list) or not raw['bins']:
        raise LabError("latency report has no bins")
    for row in raw['bins']:
        object_keys(row, {'upper', 'count'})
        upper, mass = integer(row['upper']), integer(row['count'], 0, count)
        if upper <= earlier:
            raise LabError("bin upper bounds must increase")
        bins.append({'upper': upper, 'count': mass})
        earlier = upper
    if sum(row['count'] for row in bins) != count:
        raise LabError("bin masses do not match report count")
    return {'lot': key(raw['lot']), 'source': key(raw['source']), 'bins': bins, 'count': count}


def anchors(reports):
    if not reports:
        raise LabError("no startup reports")
    counts = {entry['count'] for entry in reports}
    lots = {entry['lot'] for entry in reports}
    if len(counts) != 1 or len(lots) != 1:
        raise LabError("reports do not cover the same frozen lot and population")
    points = {-1: 0}
    for entry in reports:
        attained = 0
        for row in entry['bins']:
            if attained + row['count'] > entry['count']:
                raise LabError('report contains excess empirical mass')
            attained += row['count']
            upper = row['upper']
            if upper in points and points[upper] != attained:
                raise LabError("conflicting count at shared cut")
            points[upper] = attained
    order = sorted(points.items())
    if any(left[1] > right[1] for left, right in zip(order, order[1:])):
        raise LabError("snapshots imply a decreasing cumulative count")
    return order, counts.pop()


def canonical_coverage(reports):
    points, population = anchors(reports)
    segments = []
    before, tally = points[0]
    for upper, total in points[1:]:
        segments.append({'first': before + 1, 'last': upper, 'mass': total - tally})
        before, tally = upper, total
    return {'lot': reports[0]['lot'], 'population': population, 'segments': segments}


def redundant_cuts(reports):
    if not reports:
        return []
    anchors(reports)
    origins = {}
    for report in reports:
        for row in report['bins']:
            origins.setdefault(row['upper'], set()).add(report['source'])
    return [{'cut': cutoff, 'sources': sorted(sources)} for cutoff, sources in sorted(origins.items())
            if len(sources) > 1]

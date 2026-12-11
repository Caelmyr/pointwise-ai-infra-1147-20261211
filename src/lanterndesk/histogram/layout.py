"""Original histogram bin geometry, separate from the forecast policy."""
from ..film import LabError, integer, key, object_keys
from .snapshot import anchors


def intervals(report):
    end = -1
    filled = []
    accumulated = 0
    for row in report['bins']:
        cutoff = row['upper']
        accumulated += row['count']
        filled.append({'first': end + 1, 'last': cutoff, 'width': cutoff - end,
                       'mass': row['count'], 'cumulative': accumulated})
        end = cutoff
    return filled


def inspect_reports(reports):
    if not reports:
        return {'sources': [], 'total': 0, 'greatest_cut': None, 'observed_cuts': 0}
    points, population = anchors(reports)
    sources = []
    for entry in sorted(reports, key=lambda item: item['source']):
        bins = intervals(entry)
        sources.append({'source': entry['source'], 'bin_count': len(bins),
                        'max_cut': bins[-1]['last'], 'empty_bins': sum(not row['mass'] for row in bins)})
    return {'lot': reports[0]['lot'], 'sources': sources, 'greatest_cut': points[-1][0],
            'total': population, 'observed_cuts': len(points) - 1}


def instrument(reports, source):
    source = key(source)
    for entry in reports:
        if entry['source'] == source:
            return {'source': source, 'lot': entry['lot'], 'total': entry['count'], 'ranges': intervals(entry)}
    raise LabError("instrument was not received")


def cut_origins(reports, wanted):
    cutoff = integer(wanted, -1)
    if cutoff == -1:
        return {'cut': cutoff, 'count': 0, 'sources': [], 'physical_zero': True}
    matches = []
    count = None
    for report in reports:
        for row in intervals(report):
            if row['last'] == cutoff:
                matches.append(report['source'])
                count = row['cumulative']
                break
    return {'cut': cutoff, 'count': count, 'sources': sorted(matches), 'physical_zero': False}


def matched_inputs(reports, addition):
    for entry in reports:
        if entry['source'] == addition['source']:
            if entry != addition:
                raise LabError("conflicting same-instrument report")
            return entry, False
    anchors([*reports, addition])
    return addition, True


def inspect_bins(reports, query):
    object_keys(query, {'source', 'from', 'through'})
    lower = integer(query['from'])
    upper = integer(query['through'], lower)
    selected = instrument(reports, query['source'])
    overlap = []
    for row in selected['ranges']:
        if row['first'] > upper or row['last'] < lower:
            continue
        inside = lower <= row['first'] <= row['last'] <= upper
        overlap.append({'bin': row, 'whole_bin': inside, 'overlap_first': max(row['first'], lower),
                        'overlap_last': min(row['last'], upper)})
    return {'source': selected['source'], 'window': [lower, upper], 'hits': overlap,
            'population': selected['total']}


def support_sources(reports, cutoff):
    target = integer(cutoff, -10**9)
    witnesses = []
    for report in sorted(reports, key=lambda row: row['source']):
        bin_list = intervals(report)
        exact = cut_origins([report], target) if target >= -1 else {'count': 0}
        if target > bin_list[-1]['last']:
            exact = {'count': report['count']}
        relevant = next((row for row in bin_list if row['first'] <= target <= row['last']), None)
        witnesses.append({'source': report['source'], 'count_at_cut': exact['count'], 'bin_at_cut': relevant})
    exact_sources = [entry['source'] for entry in witnesses if entry['count_at_cut'] is not None]
    return {'cutoff': target, 'exact_sources': exact_sources, 'witnesses': witnesses}


def cohort_identity(reports):
    points, size = anchors(reports)
    return {'lot': reports[0]['lot'], 'population': size, 'last_cut': points[-1][0],
            'first_positive': next(cut for cut, count in points if count > 0),
            'source_count': len(reports)}

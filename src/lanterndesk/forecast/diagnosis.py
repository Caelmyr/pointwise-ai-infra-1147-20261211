"""Views of startup support and shift-window feasibility."""
from fractions import Fraction

from ..film import LabError, integer, object_keys
from .admission import DURATION, forecast


def windows(state):
    due = state['material']['due']
    rows = []
    for format_name, duration in sorted(DURATION.items()):
        allowance = due - duration
        result = forecast(state['reports'], allowance)
        rows.append({'format': format_name, 'ticks': duration, 'due': due,
                     'latest_wake': allowance, 'support': result})
    return {'film': state['film'], 'lot': state['material']['lot'], 'formats': rows}


def probability(row):
    population = row['total']
    return {'at_least': str(Fraction(row['certain'], population)),
            'at_most': str(Fraction(row['possible'], population)),
            'unknown_cases': row['possible'] - row['certain'], 'population': population}


def sweep(reports, positions):
    if not isinstance(positions, list) or not positions or len(positions) > 64:
        raise LabError("supply one to sixty-four forecast times")
    checked = [integer(item, -10**9) for item in positions]
    reads = [forecast(reports, position) for position in checked]
    return [{'cutoff': row['cutoff'], 'certain': row['certain'], 'possible': row['possible'],
             **probability(row)} for row in reads]


def compare_cutoffs(state, payload):
    object_keys(payload, {'before', 'after'})
    cuts = [integer(payload[name], -10**9) for name in ('before', 'after')]
    if cuts[0] > cuts[1]:
        raise LabError("comparison times must increase")
    old, new = [forecast(state['reports'], cut) for cut in cuts]
    return {'old': old, 'new': new, 'lower_gain': new['certain'] - old['certain'],
            'upper_gain': new['possible'] - old['possible'],
            'eligibility_changed': old['eligible'] != new['eligible']}


def scan(state, proposal):
    document = object_keys(proposal, {'first', 'last', 'step'})
    start = integer(document['first'], -10**9)
    end = integer(document['last'], start)
    step = integer(document['step'], 1)
    positions = range(start, end + 1, step)
    if len(positions) > 64:
        raise LabError('scan would report more than sixty-four windows')
    scans = sweep(state['reports'], list(positions))
    for point in scans:
        point['width'] = point['possible'] - point['certain']
    return {'film': state['film'], 'first': start, 'last': end, 'step': step, 'points': scans}


def project_due(state, query):
    object_keys(query, {'deadlines'})
    deadlines = query['deadlines']
    if not isinstance(deadlines, list) or not 1 <= len(deadlines) <= 32:
        raise LabError('give one to thirty-two receiving stamps')
    valid = [integer(deadline, 1) for deadline in deadlines]
    tested = []
    for due in valid:
        alternatives = {}
        for format_name, ticks in DURATION.items():
            row = forecast(state['reports'], due - ticks)
            alternatives[format_name] = {'latest_wake': row['cutoff'], 'eligible': row['eligible']}
        tested.append({'due': due, 'options': alternatives})
    return {'film': state['film'], 'current_due': state['material']['due'], 'alternatives': tested}


def visible_formats(state):
    choices = windows(state)['formats']
    return {'assured_formats': [row['format'] for row in choices if row['support']['eligible']],
            'required_due': state['material']['due'], 'film': state['film']}

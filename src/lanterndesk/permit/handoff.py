"""Custody views for the activated plan and the already exposed material."""
from ..film import LabError, mode
from ..forecast import proof_display, windows
from .inspection import plan_key


def options(state):
    response = windows(state)
    for slot in response['formats']:
        slot['selected'] = bool(state['plan'] and state['plan']['format'] == slot['format'])
        slot['available'] = state['plan'] is None and slot['support']['eligible']
        slot['evidence'] = proof_display(slot['support'])
    return response


def choice(state, requested):
    name = mode(requested)
    available = options(state)
    for row in available['formats']:
        if row['format'] == name:
            return row
    raise LabError('format is unavailable')


def handoff(state):
    plan = state['plan']
    phase = state['box']['phase']
    basic = {'film': state['film'], 'lot': state['material']['lot'],
             'phase': phase, 'deadline': state['material']['due']}
    if plan is None:
        return {**basic, 'format': None, 'started_at': None,
                'plan_digest': None, 'collected': False}
    return {**basic, 'format': plan['format'], 'started_at': state['box']['wake'],
            'plan_digest': plan_key(plan), 'collected': state['receipt'] is not None,
            'proof': proof_display(plan['proof'])}


def recorded_deadline(state):
    plan = state['plan']
    if plan is None:
        raise LabError('a plan must set the receiving window')
    entry = handoff(state)
    receipt = state['receipt']
    return {**entry, 'collected_at': receipt['at'] if receipt else None,
            'within_window': receipt['at'] <= entry['deadline'] if receipt else None}


def estimated_pickup(state, start):
    columns = options(state)
    rows = []
    for row in columns['formats']:
        projected = start + row['ticks']
        rows.append({'format': row['format'], 'expected_start': start, 'finish': projected,
                     'within_window': projected <= row['due'], 'approved': row['selected'],
                     'evidence_assured': row['support']['eligible']})
    return {'film': state['film'], 'lot': columns['lot'], 'formats': rows}


def custody(state):
    job = handoff(state)
    return {'film': job['film'], 'format': job['format'], 'phase': job['phase'],
            'reserved': job['plan_digest'] is not None, 'closed': job['collected']}

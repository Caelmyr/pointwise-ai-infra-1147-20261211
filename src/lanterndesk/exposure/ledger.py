"""Physical-event view for replaying elapsed work after a shift handoff."""
from ..film import LabError


TRANSITIONS = {'wake': 'lit', 'pause': 'dark', 'resume': 'lit'}


def lamp_rows(rows):
    work = []
    previous_at = 0
    previous_spent = 0
    for event in rows:
        action = event['verb']
        if action not in {*TRANSITIONS, 'expose'}:
            continue
        payload = event['data']
        if action in TRANSITIONS and payload['phase'] != TRANSITIONS[action]:
            raise LabError('lamp action disagrees with its durable phase')
        wall = payload['now'] - previous_at
        lit = payload['spent'] - previous_spent
        if wall < 0 or lit < 0 or lit > wall:
            raise LabError('lamp history reverses an elapsed clock')
        work.append({'id': event['id'], 'action': action, 'phase': payload['phase'],
                     'at': payload['now'], 'total_lit': payload['spent'],
                     'elapsed': wall, 'lit_delta': lit})
        previous_at = payload['now']
        previous_spent = payload['spent']
    return work


def cycles(rows):
    phases = lamp_rows(rows)
    first = phases[0]['at'] if phases else None
    last = phases[-1]['at'] if phases else None
    return {'phases': phases, 'first_wake': first, 'last_step': last,
            'elapsed_since_wake': last - first if first is not None else None,
            'pauses': sum(row['action'] == 'pause' for row in phases),
            'lit_ticks': sum(row['lit_delta'] for row in phases)}


def pause_intervals(rows):
    phases = lamp_rows(rows)
    gaps = []
    for index, event in enumerate(phases):
        if event['action'] != 'pause':
            continue
        following = phases[index + 1] if index < len(phases) - 1 else None
        if following is not None and following['action'] != 'resume':
            raise LabError('physical history ran the lamp while paused')
        gaps.append({'from': event['at'] - event['elapsed'], 'known_through': event['at'],
                     'closed': following is not None, 'lit_at_pause': event['total_lit']})
    return {'pauses': gaps, 'dark_ticks': sum(gap['known_through'] - gap['from'] for gap in gaps),
            'open_pause': bool(gaps and not gaps[-1]['closed'])}

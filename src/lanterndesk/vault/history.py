"""Inspection of durable strip records, scoped to a single physical job."""
from json import loads

from ..film import LabError, integer, object_keys


EVENTS = frozenset({'open', 'feed', 'commit-plan', 'wake', 'expose', 'pause', 'resume', 'pickup'})
STATE_FIELDS = {'material', 'reports', 'plan', 'box', 'receipt'}


def event_page(database, film, after=0, limit=100, verb=None):
    cursor = integer(after)
    cap = integer(limit, 1, 100)
    if verb is not None and (not isinstance(verb, str) or verb not in EVENTS):
        raise LabError('unknown event type')
    sql = 'SELECT id,verb,data FROM lamp_events WHERE film=? AND id>?'
    values = [film, cursor]
    if verb is not None:
        sql += ' AND verb=?'
        values.append(verb)
    values.append(cap + 1)
    rows = list(database.execute(sql + ' ORDER BY id LIMIT ?', values))
    more = len(rows) > cap
    events = [{'id': position, 'verb': action, 'data': loads(payload)}
              for position, action, payload in rows[:cap]]
    return {'film': film, 'after': cursor, 'more': more, 'events': events,
            'next': events[-1]['id'] if events else cursor}


def selection(database, film, value):
    object_keys(value, {'after', 'limit', 'verb'})
    return event_page(database, film, value['after'], value['limit'], value['verb'])


def all_events(database, film):
    last = 0
    while True:
        page = event_page(database, film, last)
        yield from page['events']
        if not page['more']:
            return
        last = page['next']


def reconstruction(events):
    result = {'material': None, 'reports': [], 'plan': None, 'box': None, 'receipt': None}
    event_count = {name: 0 for name in EVENTS}
    for entry in events:
        verb, data = entry['verb'], entry['data']
        if verb not in EVENTS:
            raise LabError('unrecognized operation in stored history')
        event_count[verb] += 1
        if verb == 'open':
            result['material'] = data
        elif verb == 'feed':
            result['reports'].append(data)
        elif verb == 'commit-plan':
            result['plan'] = data
        elif verb == 'pickup':
            result['receipt'] = data
        else:
            result['box'] = data
    return result, event_count


def integrity(database, state):
    replayed, counts = reconstruction(all_events(database, state['film']))
    default = {'phase': 'cold', 'now': 0, 'wake': None, 'spent': 0}
    boxes = replayed['box'] if replayed['box'] is not None else default
    replayed['box'] = boxes
    differences = sorted(name for name in STATE_FIELDS if replayed[name] != state[name])
    singletons = {name: count for name, count in counts.items()
                  if name in ('open', 'commit-plan', 'pickup') and count > 1}
    return {'film': state['film'], 'matches': not differences and not singletons,
            'changed': differences, 'duplicates': singletons, 'counts': counts}

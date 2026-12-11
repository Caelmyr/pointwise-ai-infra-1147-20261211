"""Find existing strips without leaking their material or decoded pixels."""
from ..film import integer, key, object_keys


def page_material(database, after=None, size=25):
    size = integer(size, 1, 100)
    previous = key(after) if after is not None else ''
    rows = list(database.execute('SELECT film FROM strips WHERE film>? ORDER BY film LIMIT ?',
                                 (previous, size + 1)))
    identifiers = [row[0] for row in rows[:size]]
    return {'films': identifiers, 'more': len(rows) > size,
            'next': identifiers[-1] if identifiers else after}


def catalog(vault, search):
    object_keys(search, {'after', 'size'})
    with vault.in_film('__catalog__') as (_, _, database):
        return page_material(database, search['after'], search['size'])


def recorded_actions(database, film):
    rows = database.execute('SELECT verb,COUNT(*) FROM lamp_events WHERE film=? GROUP BY verb', (film,))
    return {'film': film, 'actions': dict(rows)}


def last_events(database, film):
    latest = '''SELECT e.id, e.verb FROM lamp_events e
                JOIN (SELECT verb, MAX(id) AS id FROM lamp_events WHERE film=? GROUP BY verb) last
                ON e.id=last.id ORDER BY e.id'''
    return {'film': film, 'latest': [{'id': stamp, 'verb': action}
                                    for stamp, action in database.execute(latest, (film,))]}


def location(database, film):
    row = database.execute('SELECT LENGTH(state) FROM strips WHERE film=?', (film,)).fetchone()
    clocks = database.execute('SELECT MIN(id),MAX(id),COUNT(*) FROM lamp_events WHERE film=?', (film,))
    first, last, count = clocks.fetchone()
    return {'film': film, 'stored': row is not None, 'stored_characters': row[0] if row else 0,
            'first_event': first, 'last_event': last, 'event_count': count}

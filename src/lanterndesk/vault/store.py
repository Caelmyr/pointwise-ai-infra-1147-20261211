"""Small SQLite namespace for independent darkroom jobs and events."""
import json
import sqlite3
from contextlib import contextmanager

from ..exposure import undisturbed


WRITE_MODE = 'BEGIN IMMEDIATE'
READ_MODE = 'BEGIN'


def empty(film):
    return {'film': film, 'material': None, 'reports': [], 'plan': None,
            'box': undisturbed(), 'receipt': None}


def storage(connection):
    connection.execute('PRAGMA busy_timeout=3000')
    connection.execute('''CREATE TABLE IF NOT EXISTS strips(
        film TEXT PRIMARY KEY, state TEXT NOT NULL)''')
    connection.execute('''CREATE TABLE IF NOT EXISTS lamp_events(
        id INTEGER PRIMARY KEY, film TEXT NOT NULL, verb TEXT NOT NULL, data TEXT NOT NULL)''')
    connection.execute('CREATE INDEX IF NOT EXISTS by_film_stamp ON lamp_events(film,id)')


def load_state(database, film):
    row = database.execute('SELECT state FROM strips WHERE film=?', (film,)).fetchone()
    if row is None:
        return empty(film)
    stored = json.loads(row[0])
    if not isinstance(stored, dict) or stored.get('film') != film:
        raise sqlite3.DataError('stored record does not match the strip namespace')
    if set(stored) != set(empty(film)):
        raise sqlite3.DataError('stored record has an invalid envelope')
    return stored


class Vault:
    def __init__(self, filename):
        self.filename = filename

    @contextmanager
    def in_film(self, film, write=False):
        database = sqlite3.connect(self.filename)
        try:
            storage(database)
            database.execute(WRITE_MODE if write else READ_MODE)
            state = load_state(database, film)

            def commit(action, record):
                if not write:
                    raise RuntimeError("cannot commit a read")
                database.execute('INSERT OR REPLACE INTO strips(film,state) VALUES(?,?)',
                                 (film, json.dumps(state, sort_keys=True)))
                database.execute('INSERT INTO lamp_events(film,verb,data) VALUES(?,?,?)',
                                 (film, action, json.dumps(record, sort_keys=True)))

            yield state, commit, database
            database.commit()
        except BaseException:
            database.rollback()
            raise
        finally:
            database.close()

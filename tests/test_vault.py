from copy import deepcopy
from sqlite3 import connect
from lanterndesk.film import LabError
from lanterndesk.vault import Vault, catalog, empty, event_page, reconstruction, selection
from support import TemporaryDesk, fixture


class TestVault(TemporaryDesk):
    def test_empty_namespace(self):
        with self.bench.vault.in_film('a') as (current, commit, db):
            self.assertEqual(current, empty('a'))
            self.assertEqual(event_page(db, 'a')['events'], [])
            with self.assertRaisesRegex(RuntimeError, 'read'):
                commit('open', fixture('strip'))
        with connect(self.db) as database:
            self.assertEqual(database.execute('SELECT COUNT(*) FROM strips').fetchone()[0], 0)

    def test_transaction_rolls_back_on_interrupted_write(self):
        with self.assertRaisesRegex(ValueError, 'interrupted'):
            with self.bench.vault.in_film('a', True) as (state, commit, _):
                state['material'] = fixture('strip')
                commit('open', state['material'])
                raise ValueError('interrupted')
        with Vault(self.db).in_film('a') as (stored, _, db):
            self.assertIsNone(stored['material'])
            self.assertEqual(event_page(db, 'a')['events'], [])

    def test_page_cursor_excludes_other_film(self):
        for key in ('a', 'q', 'b'):
            self.populate(key)
        with Vault(self.db).in_film('q') as (_, _, db):
            page = selection(db, 'q', {'after': 0, 'limit': 1, 'verb': 'feed'})
            self.assertTrue(page['more'])
            extra = event_page(db, 'q', page['next'], 10, 'feed')
            self.assertEqual([e['data']['source'] for e in page['events'] + extra['events']], ['wide', 'zoom'])
            self.assertFalse(extra['more'])
            self.assertGreater(extra['next'], page['next'])
            self.assertEqual(event_page(db, 'q', extra['next'])['next'], extra['next'])
            with self.assertRaisesRegex(LabError, 'unknown event'):
                event_page(db, 'q', verb='what')

    def test_catalog_is_sorted_and_omits_private_fields(self):
        for key in ('d', 'a', 'c'):
            self.populate(key)
        self.assertEqual(catalog(self.bench.vault, {'after': None, 'size': 2}),
                         {'films': ['a', 'c'], 'next': 'c', 'more': True})
        self.assertEqual(catalog(self.bench.vault, {'after': 'c', 'size': 2}),
                         {'films': ['d'], 'next': 'd', 'more': False})
        self.assertEqual(catalog(self.bench.vault, {'after': 'd', 'size': 2})['films'], [])
        with self.assertRaisesRegex(LabError, 'between'):
            catalog(self.bench.vault, {'after': None, 'size': 0})

    def test_history_retains_one_activation_and_receipt(self):
        active = self.ready()
        first = self.bench.run('a', 'pickup')
        self.assertEqual(self.bench.run('a', 'commit-plan', deepcopy(active)), active)
        self.assertEqual(self.bench.run('a', 'pickup'), first)
        check = self.bench.run('a', 'integrity')
        self.assertTrue(check['matches'])
        self.assertEqual(check['counts']['commit-plan'], 1)
        self.assertEqual(check['counts']['pickup'], 1)
        self.assertEqual(check['counts']['feed'], 2)
        receipt = self.bench.run('a', 'event-index')['latest'][-1]
        self.assertEqual(receipt['verb'], 'pickup')
        self.assertEqual(receipt['id'], self.bench.run('a', 'location')['last_event'])

    def test_storage_check_detects_missing_sample(self):
        self.ready()
        self.bench.run('a', 'pickup')
        with connect(self.db) as db:
            db.execute('DELETE FROM lamp_events WHERE film=? AND verb=?', ('a', 'pickup'))
        check = self.bench.run('a', 'integrity')
        self.assertFalse(check['matches'])
        self.assertEqual(check['changed'], ['receipt'])
        self.assertEqual(check['counts']['pickup'], 0)
        self.assertNotIn('pickup', self.bench.run('a', 'actions')['actions'])

    def test_event_reconstruction_is_independent_of_store(self):
        records = [{'verb': 'open', 'data': fixture('strip')},
                   {'verb': 'feed', 'data': fixture('coarse')}]
        reading, counts = reconstruction(records)
        self.assertEqual(reading['reports'][0]['source'], 'wide')
        self.assertIsNone(reading['receipt'])
        self.assertEqual(counts['open'], 1)
        self.assertEqual(counts['feed'], 1)
        with self.assertRaisesRegex(LabError, 'unrecognized'):
            reconstruction([{'verb': 'oops', 'data': None}])

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from http.client import HTTPConnection
from io import StringIO
import json
import os
import subprocess
import sys
from threading import Thread

from lanterndesk.desk.cli import main
from lanterndesk.desk.web import serve
from lanterndesk.desk.workbench import Workbench
from lanterndesk.film import LabError
from lanterndesk.vault import Vault
from support import ROOT, TemporaryDesk, fixture, record


class TestDesk(TemporaryDesk):
    def cli(self, *args):
        stdout, stderr = StringIO(), StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(['--db', str(self.db), *args])
        return code, stdout.getvalue(), stderr.getvalue()

    def network(self):
        server = self.enterContext(serve(self.bench, '127.0.0.1', 0))
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': .01}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 1)
        self.addCleanup(server.shutdown)
        return self.enterContext(_Exchange(server.server_port))

    def test_rest_reaches_same_retained_strip(self):
        client = self.network()
        self.assertEqual(client.ask('GET', '/healthz'), (200, {'ok': True, 'service': 'lanterndesk'}))
        self.assertEqual(client.ask('POST', '/strips/a/open', fixture('strip'))[0], 200)
        self.bench.run('a', 'feed', fixture('coarse'))
        status, submitted = client.ask('GET', '/strips/a/status')
        self.assertEqual(status, 200)
        self.assertEqual(submitted, self.bench.run('a', 'status'))
        self.assertEqual(client.ask('GET', '/strips')[1]['films'], ['a'])
        self.assertEqual(client.ask('GET', '/strips/a/pickup')[0], 404)

    def test_network_document_errors_have_no_side_effect(self):
        client = self.network()
        faults = [('application/json', '{"lot":"a","lot":"b"}'), ('text/plain', '{}'),
                  ('application/json', '{"no":"file"}')]
        for media, invalid in faults:
            with self.subTest(media=media, invalid=invalid):
                self.assertEqual(client.raw('POST', '/strips/a/open', invalid, media)[0], 400)
        self.assertEqual(client.ask('GET', '/strips')[1]['films'], [])
        self.assertEqual(client.ask('POST', '/strips/a/unknown', None)[0], 400)

    def test_read_image_operates_without_vault(self):
        archive = self.dir / 'received.json'
        archive.write_text(json.dumps(record()), encoding='utf-8')
        result, text, errors = self.cli('read-image', str(archive))
        self.assertEqual((result, errors), (0, ''))
        self.assertEqual(json.loads(text)['pixels'], [12, 220, 18, 30])
        self.assertFalse(self.db.exists())
        archive.write_text('{"not":"a receipt"}', encoding='utf-8')
        result, stdout, errors = self.cli('read-image', str(archive))
        self.assertEqual((result, stdout), (2, ''))
        self.assertIn('expected fields', errors)

    def test_actual_cli_process_reopens_durable_pickup(self):
        self.ready(format_name='preview')
        issued = self.bench.run('a', 'pickup')
        env = {**os.environ, 'PYTHONPATH': str(ROOT / 'src'), 'PYTHONDONTWRITEBYTECODE': '1'}
        run = subprocess.run([sys.executable, '-m', 'lanterndesk', '--db', str(self.db), 'pickup', 'a'],
                             text=True, capture_output=True, env=env, check=True)
        self.assertEqual(json.loads(run.stdout), issued)
        self.assertEqual(json.loads(run.stdout)['at'], 5)
        self.assertEqual(run.stderr, '')

    def test_normal_rehearsal_produces_physical_receipt(self):
        code, text, errors = self.cli('demo', 'demo-bed')
        self.assertEqual((code, errors), (0, ''))
        record_document = json.loads(text)
        self.assertEqual(record_document['readback']['pixels'], [12, 220, 18, 30])
        self.assertEqual(record_document['receipt']['at'], 7)
        rebuilt = Workbench(Vault(self.db))
        self.assertEqual(rebuilt.run('demo-bed', 'pickup'), record_document['receipt'])
        self.assertTrue(rebuilt.run('demo-bed', 'integrity')['matches'])

    def test_one_strip_cannot_activate_both_artifacts(self):
        self.populate()
        full = self.install()
        other = self.bench.run('a', 'plan', 'preview')
        with self.assertRaisesRegex(LabError, 'different plan'):
            self.bench.run('a', 'commit-plan', other)
        self.assertEqual(self.bench.run('a', 'status')['plan'], full)
        with self.assertRaisesRegex(LabError, 'freezes'):
            self.bench.run('a', 'feed', fixture('coarse'))
        self.assertEqual(self.bench.run('a', 'actions')['actions']['feed'], 2)

    def test_joint_input_refusal_keeps_earlier_report(self):
        self.bench.run('a', 'open', fixture('strip'))
        self.bench.run('a', 'feed', fixture('coarse'))
        cross = {**fixture('near-strong'), 'lot': 'other-board'}
        with self.assertRaisesRegex(LabError, 'another frozen lot'):
            self.bench.run('a', 'feed', cross)
        self.assertEqual(self.bench.run('a', 'reports')['total'], 4)
        self.assertEqual(self.bench.run('a', 'feed', fixture('coarse'))['source'], 'wide')
        self.assertEqual(len(self.bench.run('a', 'status')['reports']), 1)

    def test_lamp_readout_and_regular_resume(self):
        self.populate()
        self.install()
        self.bench.run('a', 'wake', 1)
        self.bench.run('a', 'expose', 1)
        self.bench.run('a', 'pause', 1)
        restored = Workbench(Vault(self.db))
        restored.run('a', 'resume')
        self.assertEqual(restored.run('a', 'remaining')['remaining'], 4)
        self.assertEqual(restored.run('a', 'dark-cycle')['dark_ticks'], 1)
        restored.run('a', 'expose', 4)
        self.assertEqual(restored.run('a', 'pickup')['at'], 7)
        self.assertEqual(restored.run('a', 'lamp-cycle')['lit_ticks'], 5)


    def test_two_concurrent_pickup_calls_return_same_physical_receipt(self):
        self.ready()

        def collect():
            return Workbench(Vault(self.db)).run('a', 'pickup')

        with ThreadPoolExecutor(max_workers=2) as pool:
            pending = [pool.submit(collect), pool.submit(collect)]
            obtained = [future.result(timeout=2) for future in pending]
        self.assertEqual(obtained[0], obtained[1])
        self.assertEqual(obtained[0]['at'], 7)
        events = self.bench.run('a', 'events')['events']
        pickups = [entry for entry in events if entry['verb'] == 'pickup']
        self.assertEqual(len(pickups), 1)
        self.assertEqual(pickups[0]['data'], obtained[0])
        self.assertTrue(self.bench.run('a', 'integrity')['matches'])

    def test_cli_validates_legacy_input_without_erasing_film(self):
        self.populate()
        old = self.bench.run('a', 'status')
        duplicate = self.dir / 'bad-report.json'
        duplicate.write_text('{"count":4,"count":8}', encoding='utf-8')
        code, stdout, error = self.cli('feed', 'a', str(duplicate))
        self.assertEqual((code, stdout), (2, ''))
        self.assertIn('duplicate document field', error)
        self.assertEqual(self.bench.run('a', 'status'), old)
        invalid = self.dir / 'large-report.json'
        invalid.write_bytes(b' ' * 262145)
        code, stdout, error = self.cli('feed', 'a', str(invalid))
        self.assertEqual((code, stdout), (2, ''))
        self.assertIn('too large', error)
        self.assertEqual(self.bench.run('a', 'actions')['actions'], {'feed': 2, 'open': 1})


class _Exchange:
    def __init__(self, port):
        self.port = port

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def raw(self, method, path, body=None, media='application/json'):
        client = HTTPConnection('127.0.0.1', self.port, timeout=2)
        try:
            client.request(method, path, body, {'Content-Type': media})
            result = client.getresponse()
            return result.status, json.loads(result.read())
        finally:
            client.close()

    def ask(self, method, path, body=None):
        data = json.dumps(body) if method == 'POST' else None
        return self.raw(method, path, data)

"""Regression chain for GSB 1147: joint evidence bounds, format admission,
the receiving-window sign-off gate and cross-process shift handover.

The delivered reproducible shell walkthrough lives at
``scripts/gsb_walkthrough.sh``; the last test here reruns it end to end.
"""
import json
import os
import shutil
import socket
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from http.client import HTTPConnection
from io import StringIO
from threading import Thread
from unittest import TestCase

from lanterndesk.desk.cli import main
from lanterndesk.desk.web import serve
from lanterndesk.desk.workbench import Workbench
from lanterndesk.film import LabError, compare_set, receiver
from lanterndesk.forecast import forecast
from lanterndesk.vault import Vault
from support import ROOT, TemporaryDesk, fixture


STRONG_PAIR = ['coarse', 'near-strong']
WEAK_PAIR = ['coarse', 'near-uncertain']


def pair_documents(names):
    return [fixture(name) for name in names]


class TestJointIntervalBounds(TestCase):
    """All compatible reports constrain one frozen denominator; no midpoint
    or within-bin placement assumptions."""

    def test_strong_and_weak_pairs_give_real_admission_difference(self):
        strong = pair_documents(STRONG_PAIR)
        weak = pair_documents(WEAK_PAIR)
        # due=8: full format (5 lit grids) starts no later than grid 3.
        self.assertEqual(forecast(strong, 3),
                         {'cutoff': 3, 'certain': 3, 'possible': 3,
                          'total': 4, 'eligible': True})
        # preview format (3 lit grids) starts no later than grid 5.
        self.assertEqual(forecast(strong, 5),
                         {'cutoff': 5, 'certain': 3, 'possible': 4,
                          'total': 4, 'eligible': True})
        self.assertEqual(forecast(weak, 3),
                         {'cutoff': 3, 'certain': 2, 'possible': 3,
                          'total': 4, 'eligible': False})
        self.assertEqual(forecast(weak, 5),
                         {'cutoff': 5, 'certain': 3, 'possible': 4,
                          'total': 4, 'eligible': True})

    def test_same_denominator_at_every_cutoff_and_pair(self):
        for names in (STRONG_PAIR, WEAK_PAIR):
            reports = pair_documents(names)
            for cutoff in (-10**9, -5, -1, 0, 2, 3, 4, 5, 6, 9, 10**9):
                row = forecast(reports, cutoff)
                self.assertEqual(row['total'], 4)
                self.assertLessEqual(row['certain'], row['possible'])
                self.assertLessEqual(row['possible'], row['total'])
                self.assertEqual(row['eligible'], 4 * row['certain'] >= 3 * row['total'])
        self.assertEqual(forecast(pair_documents(STRONG_PAIR), -10**9),
                         {'cutoff': -10**9, 'certain': 0, 'possible': 0,
                          'total': 4, 'eligible': False})
        self.assertEqual(forecast(pair_documents(WEAK_PAIR), 10**9)['certain'], 4)

    def test_straddling_bin_keeps_uncertain_width(self):
        weak = pair_documents(WEAK_PAIR)
        at_full_cutoff = forecast(weak, 3)
        self.assertEqual(at_full_cutoff['possible'] - at_full_cutoff['certain'], 1)
        # The single mass in atomic interval [3,4] may sit at grid 3 or 4;
        # nothing in the observations places it inside the bin.
        self.assertEqual(forecast(weak, 4)['certain'], 3)
        strong = pair_documents(STRONG_PAIR)
        self.assertEqual((forecast(strong, 5)['certain'],
                         forecast(strong, 5)['possible']), (3, 4))

    def test_order_swap_is_equivalent(self):
        strong = pair_documents(STRONG_PAIR)
        swapped = list(reversed(strong))
        weak = pair_documents(WEAK_PAIR)
        weak_swapped = list(reversed(weak))
        for cutoff in (-1, 2, 3, 4, 5, 6):
            self.assertEqual(forecast(swapped, cutoff), forecast(strong, cutoff))
            self.assertEqual(forecast(weak_swapped, cutoff), forecast(weak, cutoff))

    def test_synonymous_cut_points_are_equivalent(self):
        redundant_strong = {
            'lot': 'deck-8', 'source': 'check-syn', 'count': 4,
            'bins': [{'upper': 2, 'count': 3}, {'upper': 4, 'count': 0},
                     {'upper': 6, 'count': 1}]}
        strong = pair_documents(STRONG_PAIR)
        with_syn = strong + [redundant_strong]
        for cutoff in (3, 5):
            self.assertEqual(forecast(with_syn, cutoff), forecast(strong, cutoff))

        redundant_weak = {
            'lot': 'deck-8', 'source': 'check-syn-w', 'count': 4,
            'bins': [{'upper': 2, 'count': 2}, {'upper': 4, 'count': 1},
                     {'upper': 6, 'count': 1}]}
        weak = pair_documents(WEAK_PAIR)
        with_syn_weak = weak + [redundant_weak]
        for cutoff in (3, 5):
            self.assertEqual(forecast(with_syn_weak, cutoff), forecast(weak, cutoff))

    def test_incompatible_reports_still_rejected(self):
        from lanterndesk.histogram import anchors
        coarse = fixture('coarse')
        conflicting = {**fixture('near-strong'),
                       'bins': [{'upper': 4, 'count': 2}, {'upper': 6, 'count': 2}]}
        with self.assertRaisesRegex(LabError, 'shared cut'):
            anchors([coarse, conflicting])
        with self.assertRaisesRegex(LabError, 'same frozen lot'):
            anchors([coarse, {**fixture('near-strong'), 'lot': 'other'}])


class TestWorkOrderChain(TemporaryDesk):
    def cli_main(self, *args):
        stdout, stderr = StringIO(), StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(['--db', str(self.db), *args])
        return code, stdout.getvalue(), stderr.getvalue()

    def test_strong_work_order_admits_full_with_exact_three_quarters(self):
        self.populate('strong', 'strong')
        full = self.bench.run('strong', 'plan', 'full')
        self.assertEqual(full['format'], 'full')
        self.assertEqual(full['proof'],
                         {'cutoff': 3, 'certain': 3, 'possible': 3,
                          'total': 4, 'eligible': True})
        preview = self.bench.run('strong', 'plan', 'preview')
        self.assertEqual(preview['proof'],
                         {'cutoff': 5, 'certain': 3, 'possible': 4,
                          'total': 4, 'eligible': True})

    def test_weak_work_order_refuses_full_but_runs_preview_to_grid_five(self):
        self.populate('weak', 'uncertain')
        with self.assertRaisesRegex(LabError, 'insufficient assured'):
            self.bench.run('weak', 'plan', 'full')
        with self.assertRaisesRegex(LabError, 'insufficient assured'):
            self.bench.run('weak', 'plan')  # bare plan keeps the full default
        preview = self.install('weak', 'preview')
        self.assertEqual(preview['format'], 'preview')
        self.assertEqual(preview['proof']['eligible'], True)
        self.bench.run('weak', 'wake', 2)
        box = self.bench.run('weak', 'expose', 3)
        self.assertEqual((box['now'], box['phase']), (5, 'ready'))
        receipt = self.bench.run('weak', 'pickup')
        self.assertEqual((receipt['at'], receipt['format'], receipt['width']),
                         (5, 'preview', 2))
        self.assertEqual(receiver(receipt)['pixels'], [116, 24])
        # Activation freezes the startup reports, as before.
        with self.assertRaisesRegex(LabError, 'freezes'):
            self.bench.run('weak', 'feed', fixture('coarse'))

    def test_daily_preview_is_one_artifact_and_full_cannot_replace_it(self):
        # Chosen daily default strategy for the near-strong order: preview,
        # because grid-2 lighting yields completion at the grid-5 first review.
        self.populate('daily', 'strong')
        plan = self.install('daily', 'preview')
        self.assertEqual(plan['format'], 'preview')
        self.bench.run('daily', 'wake', 2)
        self.bench.run('daily', 'expose', 3)
        receipt = self.bench.run('daily', 'pickup')
        self.assertEqual(receipt['at'], 5)
        self.assertEqual(receipt['pgm'], 'P2\n2 1\n255\n116 24\n')
        reading = receiver(receipt)
        self.assertEqual(reading['pixels'], [116, 24])
        self.assertEqual(reading['tones']['max_contrast'], 92)
        self.assertEqual(self.bench.run('daily', 'actions')['actions']['pickup'], 1)

        # Verbatim original ticket resend is reused without a second record.
        resent = self.bench.run('daily', 'commit-plan', plan)
        self.assertEqual(resent, plan)
        self.assertEqual(self.bench.run('daily', 'actions')['actions']['commit-plan'], 1)

        # Explicit full selection is evidence-legal here but cannot take over
        # the same physical cassette after its preview freeze.
        full_ticket = self.bench.run('daily', 'plan', 'full')
        with self.assertRaisesRegex(LabError, 'different plan'):
            self.bench.run('daily', 'commit-plan', full_ticket)
        self.assertEqual(self.bench.run('daily', 'pickup'), receipt)
        self.assertEqual(self.bench.run('daily', 'actions')['actions']['pickup'], 1)

    def test_full_detail_tradeoff_and_common_precision_compare(self):
        self.populate('detail', 'strong')
        self.install('detail', 'full')
        self.bench.run('detail', 'wake', 2)
        self.bench.run('detail', 'expose', 5)
        full = self.bench.run('detail', 'pickup')
        self.assertEqual((full['at'], full['width']), (7, 4))
        full_read = receiver(full)
        self.assertEqual(full_read['pixels'], [12, 220, 18, 30])
        self.assertEqual(full_read['peak'], 220)
        self.assertEqual(full_read['tones']['max_contrast'], 208)

        self.populate('routine', 'strong')
        self.install('routine', 'preview')
        self.bench.run('routine', 'wake', 2)
        self.bench.run('routine', 'expose', 3)
        preview = self.bench.run('routine', 'pickup')
        self.assertEqual(preview['at'], 5)

        # The offline comparator lowers the four-point full image to the two
        # preview stations; the pairwise averages are exactly the preview.
        pair = compare_set([{**full, 'film': 'format-pair'},
                           {**preview, 'film': 'format-pair'}])
        comparison = pair['comparisons'][0]
        self.assertEqual(comparison['width_compared'], 2)
        self.assertTrue(comparison['same_samples'])
        self.assertEqual([o['delta'] for o in comparison['observations']], [0, 0])

    def test_normal_start_pickup_succeeds_and_grid_four_slow_start_is_refused(self):
        # Same approved full evidence, normal grid-2 start.
        self.populate('full-ok', 'strong')
        self.install('full-ok', 'full')
        self.bench.run('full-ok', 'wake', 2)
        self.bench.run('full-ok', 'expose', 5)
        receipt = self.bench.run('full-ok', 'pickup')
        self.assertEqual(receipt['at'], 7)
        self.assertEqual(receipt['format'], 'full')

        # Same approved full evidence, slow grid-4 start -> completion 9 > due 8.
        self.populate('full-late', 'strong')
        self.install('full-late', 'full')
        self.bench.run('full-late', 'wake', 4)
        box = self.bench.run('full-late', 'expose', 5)
        self.assertEqual((box['now'], box['phase']), (9, 'ready'))
        with self.assertRaisesRegex(LabError, 'after receiving window due 8'):
            self.bench.run('full-late', 'pickup')
        self.assertIsNone(self.bench.run('full-late', 'status')['receipt'])
        self.assertNotIn('pickup', self.bench.run('full-late', 'actions')['actions'])

        # Through the real CLI entry the business refusal is exit code 2 and
        # leaves stdout empty; a reopened workbench still has no receipt.
        code, stdout, stderr = self.cli_main('pickup', 'full-late')
        self.assertEqual((code, stdout), (2, ''))
        self.assertIn('after receiving window due 8', stderr)
        reopened = Workbench(Vault(self.db))
        with self.assertRaisesRegex(LabError, 'after receiving window'):
            reopened.run('full-late', 'pickup')
        self.assertIsNone(reopened.run('full-late', 'status')['receipt'])

    def test_cli_evidence_refusal_is_exit_two(self):
        self.populate('weak-cli', 'uncertain')
        code, stdout, stderr = self.cli_main('plan', 'weak-cli', '--format', 'full')
        self.assertEqual((code, stdout), (2, ''))
        self.assertIn('insufficient assured', stderr)


class TestHTTPGate(TemporaryDesk):
    def _port(self):
        server = self.enterContext(serve(self.bench, '127.0.0.1', 0))
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.01}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 1)
        self.addCleanup(server.shutdown)
        return server.server_port

    def _post(self, port, path, body):
        connection = HTTPConnection('127.0.0.1', port, timeout=2)
        try:
            connection.request('POST', path, json.dumps(body),
                               {'Content-Type': 'application/json'})
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def test_http_shares_evidence_and_window_rules(self):
        self.populate('late-http', 'strong')
        self.install('late-http', 'full')
        self.bench.run('late-http', 'wake', 4)
        self.bench.run('late-http', 'expose', 5)

        self.populate('weak-http', 'uncertain')

        port = self._port()
        status, payload = self._post(port, '/strips/late-http/pickup', None)
        self.assertEqual(status, 400)
        self.assertIn('after receiving window due 8', payload['error'])

        status, payload = self._post(port, '/strips/weak-http/plan', 'full')
        self.assertEqual(status, 400)
        self.assertIn('insufficient assured', payload['error'])

        status, payload = self._post(port, '/strips/late-http/forecast', 3)
        self.assertEqual(status, 200)
        self.assertEqual((payload['certain'], payload['possible']), (3, 3))


class TestCrossProcessHandover(TemporaryDesk):
    def subprocess_cli(self, *args):
        env = {**os.environ,
                'PYTHONPATH': str(ROOT / 'src'),
                'PYTHONDONTWRITEBYTECODE': '1'}
        return subprocess.run([sys.executable, '-m', 'lanterndesk',
                                '--db', str(self.db), *args],
                               text=True, capture_output=True, env=env, timeout=60)

    def _install_full_via_cli(self, film, sample='strong'):
        examples = ROOT / 'examples'
        self.assertEqual(self.subprocess_cli('open', film, str(examples / 'strip.json')).returncode, 0)
        self.assertEqual(self.subprocess_cli('feed', film, str(examples / 'coarse.json')).returncode, 0)
        self.assertEqual(self.subprocess_cli('feed', film, str(examples / f'near-{sample}.json')).returncode, 0)
        plan_run = self.subprocess_cli('plan', film, '--format', 'full')
        self.assertEqual(plan_run.returncode, 0, plan_run.stderr)
        ticket = self.dir / f'{film}-ticket.json'
        ticket.write_text(plan_run.stdout, encoding='utf-8')
        committed = self.subprocess_cli('commit-plan', film, str(ticket))
        self.assertEqual(committed.returncode, 0, committed.stderr)
        return ticket, json.loads(plan_run.stdout)

    def test_normal_stop_retains_dose_and_new_process_collects_full_at_due(self):
        film = 'hand-ok'
        ticket, plan = self._install_full_via_cli(film)
        self.assertEqual(self.subprocess_cli('wake', film, '2').returncode, 0)
        self.assertEqual(self.subprocess_cli('expose', film, '3').returncode, 0)
        paused = self.subprocess_cli('pause', film, '1')
        self.assertEqual(paused.returncode, 0, paused.stderr)
        self.assertEqual(json.loads(paused.stdout),
                         {'phase': 'dark', 'now': 6, 'spent': 3, 'wake': 2})

        # A brand-new process takes over the same library.
        schedule = json.loads(self.subprocess_cli('delivery-time', film).stdout)
        self.assertEqual(schedule['remaining'], 2)
        self.assertEqual(schedule['finish_if_continuous'], 8)
        self.assertTrue(schedule['remaining_fits'])

        resumed = self.subprocess_cli('resume', film)
        self.assertEqual(resumed.returncode, 0, resumed.stderr)
        self.assertEqual(json.loads(resumed.stdout)['phase'], 'lit')
        self.assertEqual(self.subprocess_cli('expose', film, '2').returncode, 0)

        picked = self.subprocess_cli('pickup', film)
        self.assertEqual(picked.returncode, 0, picked.stderr)
        receipt = json.loads(picked.stdout)
        self.assertEqual(receipt,
                         {'film': film, 'format': 'full', 'at': 8, 'width': 4,
                          'pgm': 'P2\n4 1\n255\n12 220 18 30\n'})

        # The portable receipt is read on a workstation without the library.
        receipt_file = self.dir / f'{film}-receipt.json'
        receipt_file.write_text(picked.stdout, encoding='utf-8')
        read = self.subprocess_cli('read-image', str(receipt_file))
        self.assertEqual(read.returncode, 0, read.stderr)
        self.assertEqual(json.loads(read.stdout)['pixels'], [12, 220, 18, 30])

        # Original cassette state and original plan ticket read back across
        # processes; re-sending the ticket is the same frozen plan.
        bound = self.subprocess_cli('bound-plan', film)
        self.assertEqual(bound.returncode, 0, bound.stderr)
        self.assertEqual(json.loads(bound.stdout)['plan']['proof'], plan['proof'])
        resent = self.subprocess_cli('commit-plan', film, str(ticket))
        self.assertEqual(resent.returncode, 0, resent.stderr)
        self.assertEqual(json.loads(resent.stdout)['proof'], plan['proof'])
        again = self.subprocess_cli('pickup', film)
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertEqual(json.loads(again.stdout), receipt)

        integrity = self.bench.run(film, 'integrity')
        self.assertTrue(integrity['matches'], integrity)
        self.assertEqual(integrity['counts']['pickup'], 1)
        self.assertEqual(integrity['counts']['commit-plan'], 1)

    def test_extended_stop_is_unreachable_at_takeover_and_keeps_scene(self):
        film = 'hand-late'
        self._install_full_via_cli(film)
        self.assertEqual(self.subprocess_cli('wake', film, '2').returncode, 0)
        self.assertEqual(self.subprocess_cli('expose', film, '3').returncode, 0)
        paused = self.subprocess_cli('pause', film, '2')
        self.assertEqual(paused.returncode, 0, paused.stderr)
        self.assertEqual(json.loads(paused.stdout)['now'], 7)

        schedule = json.loads(self.subprocess_cli('delivery-time', film).stdout)
        self.assertEqual(schedule['finish_if_continuous'], 9)
        self.assertFalse(schedule['remaining_fits'])

        resumed = self.subprocess_cli('resume', film)
        self.assertEqual(resumed.returncode, 2)
        self.assertIn('remaining exposure cannot finish', resumed.stderr)

        picked = self.subprocess_cli('pickup', film)
        self.assertEqual(picked.returncode, 2)
        self.assertIn('not ready', picked.stderr)

        status = json.loads(self.subprocess_cli('status', film).stdout)
        self.assertIsNone(status['receipt'])
        self.assertEqual(status['box'], {'phase': 'dark', 'now': 7,
                                         'spent': 3, 'wake': 2})
        actions = json.loads(self.subprocess_cli('actions', film).stdout)
        self.assertNotIn('pickup', actions['actions'])
        events = json.loads(self.subprocess_cli('events', film).stdout)
        self.assertEqual([e['verb'] for e in events['events']][-1], 'pause')

        integrity = self.bench.run(film, 'integrity')
        self.assertTrue(integrity['matches'], integrity)
        self.assertEqual(integrity['changed'], [])


class TestDeliveredWalkthroughScript(TemporaryDesk):
    def test_scripts_gsb_walkthrough_sh_passes(self):
        if shutil.which('bash') is None:
            self.skipTest('bash is required to rerun the delivered steps')
        socket_handle = socket.socket()
        try:
            socket_handle.bind(('127.0.0.1', 0))
            port = socket_handle.getsockname()[1]
        finally:
            socket_handle.close()
        run_dir = self.dir / 'gsb-walkthrough'
        env = {**os.environ,
                'LANTERNDESK_RUN_DIR': str(run_dir),
                'LANTERNDESK_HTTP_PORT': str(port),
                'PYTHONPATH': str(ROOT / 'src'),
                'PYTHONDONTWRITEBYTECODE': '1'}
        proc = subprocess.run(['bash', str(ROOT / 'scripts' / 'gsb_walkthrough.sh')],
                              text=True, capture_output=True, env=env, timeout=300)
        self.assertEqual(proc.returncode, 0,
                         f'stdout tail:\n{proc.stdout[-6000:]}\nstderr:\n{proc.stderr[-4000:]}')
        self.assertIn('CHECKS PASSED', proc.stdout)
        for artifact in ('gsb-daily-preview-receipt.json',
                         'gsb-detail-full-receipt.json',
                         'gsb-full-ok-receipt.json',
                         'gsb-hand-ok-receipt.json',
                         'lantern.sqlite'):
            self.assertTrue((run_dir / artifact).exists(), artifact)

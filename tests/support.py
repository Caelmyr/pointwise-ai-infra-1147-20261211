from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import json

from lanterndesk.desk.workbench import Workbench
from lanterndesk.exposure import undisturbed
from lanterndesk.vault import Vault


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / 'examples'


def fixture(name):
    return json.loads((EXAMPLES / (name + '.json')).read_text(encoding='utf-8'))


def dispatch(proof=None):
    if proof is None:
        proof = {'cutoff': 3, 'certain': 3, 'possible': 3, 'total': 4, 'eligible': True}
    return {'format': 'full', 'lot': 'deck-8', 'film': 'a', 'due': 8, 'duration': 5, 'proof': proof}


def state(with_plan=False):
    return {'film': 'a', 'material': fixture('strip'), 'plan': dispatch() if with_plan else None,
            'reports': [fixture('coarse'), fixture('near-strong')], 'box': undisturbed(), 'receipt': None}


def record(format_name='full', film='a', at=7):
    width, pixels = (4, '12 220 18 30') if format_name == 'full' else (2, '116 24')
    return {'format': format_name, 'film': film, 'at': at, 'width': width,
            'pgm': f'P2\n{width} 1\n255\n{pixels}\n'}


class TemporaryDesk(TestCase):
    def setUp(self):
        self.dir = Path(self.enterContext(TemporaryDirectory()))
        self.db = self.dir / 'lantern.sqlite'
        self.bench = Workbench(Vault(self.db))

    def populate(self, film='a', sample='strong'):
        self.bench.run(film, 'open', fixture('strip'))
        self.bench.run(film, 'feed', fixture('coarse'))
        self.bench.run(film, 'feed', fixture('near-' + sample))

    def install(self, film='a', format_name='full'):
        initial = self.bench.run(film, 'plan', format_name)
        self.assertEqual(self.bench.run(film, 'commit-plan', deepcopy(initial)), initial)
        return initial

    def ready(self, film='a', format_name='full', wake=2):
        self.populate(film)
        plan = self.install(film, format_name)
        self.bench.run(film, 'wake', wake)
        box = self.bench.run(film, 'expose', plan['duration'])
        self.assertEqual(box['phase'], 'ready')
        return plan

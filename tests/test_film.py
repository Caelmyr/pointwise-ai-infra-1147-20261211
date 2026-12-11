from unittest import TestCase
from lanterndesk.film import (LabError, compare_set, image_id, inspect, material, picture_scope,
                              read_document, read_pgm, receiver, stripe_profile)
from support import fixture, record


class TestFilm(TestCase):
    def test_physical_material(self):
        raw = fixture('strip')
        checked = material(raw)
        self.assertEqual(checked, raw)
        raw['pixels'].pop()
        self.assertEqual(checked['pixels'], [12, 220, 18, 30])
        with self.assertRaisesRegex(LabError, 'four'):
            material(raw)
        with self.assertRaisesRegex(LabError, 'between'):
            material({**checked, 'due': True})

    def test_portable_reading(self):
        archive = record()
        seen = receiver(archive)
        self.assertEqual(seen['pixels'], [12, 220, 18, 30])
        self.assertEqual(seen['at'], 7)
        self.assertEqual(seen['width'], 4)
        self.assertEqual(seen['tones']['max_contrast'], 208)
        self.assertEqual(seen['digest'], image_id(archive))

    def test_pgm_alphabet_and_size(self):
        for source in ('P5\n2 1\n255\n0 1', 'P2\n2 1\n255\n0 256', 'P2\n4 1\n255\n0 1',
                       'P2\n2 1\n255\n0 é', 'P2\n2 1\n255\n-1 2', 'P2\n2 3\n255\n1 2'):
            with self.subTest(source=source), self.assertRaises(LabError):
                read_pgm(source)
        with self.assertRaisesRegex(LabError, 'label'):
            inspect({**record(), 'format': 'preview'})

    def test_image_content_identity(self):
        image = record()
        self.assertEqual(image_id(image), image_id({**image, 'pgm': image['pgm'].replace('\n', ' ')}))
        self.assertNotEqual(image_id(image), image_id({**image, 'at': 8}))
        with self.assertRaisesRegex(LabError, 'identifier'):
            image_id({**image, 'film': 'a/b'})

    def test_comparison_at_common_width(self):
        comparison = compare_set([record(), record('preview', at=5)])
        self.assertEqual(comparison['reference'], image_id(record()))
        result = comparison['comparisons'][0]
        self.assertFalse(result['same_format'])
        self.assertTrue(result['same_samples'])
        self.assertEqual(result['width_compared'], 2)
        self.assertEqual([point['delta'] for point in result['observations']], [0, 0])
        with self.assertRaisesRegex(LabError, 'different material'):
            compare_set([record(), record(film='b')])

    def test_json_input_limits(self):
        self.assertEqual(read_document(b'{"raw":[2,3],"name":"roll"}'), {'raw': [2, 3], 'name': 'roll'})
        faults = {b'{"x":{"q":1,"q":2}}': 'duplicate', b'"\xff"': 'UTF-8',
                  b'[' * 262145: 'large', b'{"n":NaN}': 'numeric constant',
                  b'{"n":-123456789012345678901}': 'precision'}
        for body, message in faults.items():
            with self.subTest(message=message), self.assertRaisesRegex(LabError, message):
                read_document(body)

    def test_optical_profiles(self):
        profiles = picture_scope(fixture('strip'))['formats']
        self.assertEqual([(row['width'], row['tone_peak']) for row in profiles], [(2, 116), (4, 220)])
        bars = stripe_profile([12, 220, 220, 30])
        self.assertEqual(bars['peak_indices'], [1, 2])
        self.assertEqual(bars['mean_level'], {'numerator': 482, 'denominator': 4})
        self.assertEqual(bars['signed_neighbor_deltas'], [208, 0, -190])

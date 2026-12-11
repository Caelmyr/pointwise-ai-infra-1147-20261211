from unittest import TestCase
from lanterndesk.film import LabError
from lanterndesk.histogram import (anchors, canonical_coverage, cohort_identity, cut_origins,
                                  inspect_bins, inspect_reports, instrument, matched_inputs,
                                  redundant_cuts, snapshot, support_sources)
from support import fixture, state


class TestHistogram(TestCase):
    def test_bin_edges_are_inclusive(self):
        wide = fixture('coarse')
        self.assertEqual(snapshot(wide), wide)
        reading = instrument([wide], 'wide')
        self.assertEqual(reading['ranges'], [{'first': 0, 'last': 4, 'width': 5, 'mass': 3, 'cumulative': 3},
                                             {'first': 5, 'last': 6, 'width': 2, 'mass': 1, 'cumulative': 4}])
        self.assertEqual(reading['total'], 4)

    def test_report_validation(self):
        wide = fixture('coarse')
        for mods, problem in [({'count': 5}, 'mass'), ({'bins': []}, 'no bins'),
                              ({'bins': [{'upper': 0, 'count': 1}, {'upper': 0, 'count': 3}]}, 'increase'),
                              ({'source': 'bad space'}, 'identifier'), ({'count': 0}, 'between')]:
            with self.subTest(problem=problem), self.assertRaisesRegex(LabError, problem):
                snapshot({**wide, **mods})

    def test_one_empirical_population(self):
        wide, zoom = state()['reports']
        common, count = anchors([wide, zoom])
        self.assertEqual(count, 4)
        self.assertEqual(common, [(-1, 0), (2, 3), (4, 3), (6, 4)])
        for changed in ({'lot': 'irrelevant'}, {'count': 5}):
            with self.assertRaisesRegex(LabError, 'same frozen lot'):
                anchors([wide, {**zoom, **changed}])

    def test_rejected_joint_registration(self):
        wide, zoom = state()['reports']
        failing = {'lot': 'deck-8', 'source': 'other', 'count': 4,
                   'bins': [{'upper': 3, 'count': 4}]}
        with self.assertRaisesRegex(LabError, 'decreasing'):
            anchors([wide, snapshot(failing)])
        with self.assertRaisesRegex(LabError, 'shared cut'):
            anchors([wide, {**zoom, 'bins': [{'upper': 4, 'count': 2}, {'upper': 6, 'count': 2}]}])
        with self.assertRaisesRegex(LabError, 'same-instrument'):
            matched_inputs([zoom], fixture('near-uncertain'))
        self.assertEqual(matched_inputs([wide, zoom], wide), (wide, False))

    def test_joint_observed_cuts_in_order(self):
        inputs = state()['reports']
        self.assertEqual(redundant_cuts(inputs), [{'cut': 6, 'sources': ['wide', 'zoom']}])
        self.assertEqual(cut_origins(inputs, 3)['count'], None)
        self.assertEqual(cut_origins(inputs, 4)['sources'], ['wide'])
        self.assertTrue(cut_origins(inputs, -1)['physical_zero'])
        self.assertEqual(canonical_coverage(inputs)['segments'], [
            {'first': 0, 'last': 2, 'mass': 3}, {'first': 3, 'last': 4, 'mass': 0},
            {'first': 5, 'last': 6, 'mass': 1}])

    def test_overlap_view_never_slices_mass(self):
        inputs = state()['reports']
        overlap = inspect_bins(inputs, {'source': 'wide', 'from': 4, 'through': 6})['hits']
        self.assertEqual([row['whole_bin'] for row in overlap], [False, True])
        self.assertEqual([row['bin']['mass'] for row in overlap], [3, 1])
        self.assertEqual(overlap[0]['overlap_first'], 4)
        with self.assertRaisesRegex(LabError, 'not received'):
            instrument(inputs, 'missing')

    def test_resolution_view(self):
        inputs = state()['reports']
        view = inspect_reports(inputs)
        self.assertEqual(view['observed_cuts'], 3)
        self.assertEqual(view['total'], 4)
        self.assertEqual(cohort_identity(inputs)['first_positive'], 2)
        points = support_sources(inputs, 2)['witnesses']
        self.assertEqual([row['count_at_cut'] for row in points], [None, 3])
        self.assertEqual(inspect_reports([])['sources'], [])


    def test_derived_evidence_is_invariant_to_redundant_cut_and_sort_order(self):
        wide, zoom = state()['reports']
        repeat = {**wide, 'source': 'check', 'bins': [{'upper': 2, 'count': 3},
                                                    {'upper': 4, 'count': 0}, {'upper': 6, 'count': 1}]}
        expected = canonical_coverage([wide, zoom])
        self.assertEqual(canonical_coverage([zoom, wide]), expected)
        self.assertEqual(canonical_coverage([repeat, zoom, wide]), expected)
        self.assertEqual(anchors([repeat, zoom, wide]), anchors([wide, zoom]))
        self.assertEqual(cohort_identity([wide, repeat, zoom])['population'], 4)

    def test_reports_with_no_observations_are_not_zero_support(self):
        self.assertEqual(inspect_reports([])['greatest_cut'], None)
        self.assertEqual(inspect_reports([])['total'], 0)
        with self.assertRaisesRegex(LabError, 'no startup reports'):
            canonical_coverage([])
        observed = snapshot({'lot': 'zero-cut', 'source': 'wide', 'count': 2,
                             'bins': [{'upper': 1, 'count': 0}, {'upper': 2, 'count': 2}]})
        self.assertEqual(cut_origins([observed], 1)['count'], 0)
        self.assertEqual(inspect_reports([observed])['total'], 2)

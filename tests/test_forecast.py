from unittest import TestCase
from lanterndesk.film import LabError
from lanterndesk.forecast import (assay, checked_forecast, classify, compare_assays, compare_cutoffs,
                                 forecast, observed_support, probability, project_due, scan,
                                 support_grade, visible_formats)
from support import fixture, state


class TestForecast(TestCase):
    def test_observed_thresholds_with_single_report(self):
        data = [fixture('coarse')]
        self.assertEqual(forecast(data, 4), {'cutoff': 4, 'certain': 3, 'possible': 3,
                                              'total': 4, 'eligible': True})
        self.assertEqual(forecast(data, 6)['certain'], 4)
        self.assertEqual(forecast(data, -1)['possible'], 0)
        with self.assertRaisesRegex(LabError, 'no startup'):
            forecast([], 4)

    def test_exact_observed_source(self):
        current = state()
        self.assertEqual(observed_support(current, 2), {'cutoff': 2, 'count': 3, 'population': 4, 'kind': 'exact'})
        self.assertEqual(observed_support(current, -3)['count'], 0)
        self.assertEqual(observed_support(current, 12)['count'], 4)
        self.assertIsNone(observed_support(current, 3)['count'])
        with self.assertRaisesRegex(LabError, 'between'):
            observed_support(current, False)

    def test_support_labels_round_up(self):
        expected = {'required': 4, 'status': 'assured'}
        self.assertEqual(support_grade(4, 5, 5), expected)
        self.assertEqual(support_grade(3, 5, 5)['status'], 'need-narrower-report')
        self.assertEqual(support_grade(3, 3, 5)['status'], 'out-of-range')
        self.assertEqual(classify([fixture('coarse')], 4)['required'], 3)
        self.assertEqual(classify([fixture('coarse')], 4)['status'], 'assured')

    def test_evidence_documents(self):
        current = forecast([fixture('coarse')], 4)
        self.assertEqual(checked_forecast(current), current)
        for overrides in ({'eligible': 1}, {'total': False}, {'certain': 4, 'possible': 3}, {'eligible': False}):
            with self.subTest(overrides=overrides), self.assertRaises(LabError):
                checked_forecast({**current, **overrides})
        wide = {**current, 'certain': 2, 'possible': 3, 'eligible': False}
        self.assertEqual(probability(wide), {'at_least': '1/2', 'at_most': '3/4', 'population': 4, 'unknown_cases': 1})

    def test_audit_and_monotone_review(self):
        blank = state()
        left, right = [forecast(blank['reports'], t) for t in (4, 6)]
        result = compare_assays(blank, [left, right])
        self.assertEqual((result['compared'], result['matches']), (2, 2))
        self.assertEqual([row['cutoff'] for row in result['points']], [4, 6])
        self.assertFalse(assay(blank, {**left, 'total': 5, 'eligible': False})['population_matches'])
        with self.assertRaisesRegex(LabError, 'increasing'):
            compare_assays(blank, [right, left])
        with self.assertRaisesRegex(LabError, 'single denominator'):
            compare_assays(blank, [left, {**right, 'total': 5}])

    def test_scheduled_window_introspection(self):
        blank = state()
        scenarios = project_due(blank, {'deadlines': [1, 8]})
        self.assertEqual(scenarios['current_due'], 8)
        self.assertEqual(scenarios['alternatives'][0]['options']['full']['latest_wake'], -4)
        self.assertFalse(scenarios['alternatives'][0]['options']['preview']['eligible'])
        self.assertTrue(scenarios['alternatives'][1]['options']['full']['eligible'])
        self.assertEqual(visible_formats(blank)['assured_formats'], ['full', 'preview'])
        with self.assertRaisesRegex(LabError, 'thirty-two'):
            project_due(blank, {'deadlines': []})

    def test_scan_checks_size_and_order(self):
        working = state()
        report = scan(working, {'first': 4, 'last': 6, 'step': 2})
        self.assertEqual([entry['cutoff'] for entry in report['points']], [4, 6])
        self.assertEqual([entry['certain'] for entry in report['points']], [3, 4])
        self.assertEqual(report['points'][0]['width'], 0)
        self.assertEqual(compare_cutoffs(working, {'before': 4, 'after': 6})['lower_gain'], 1)
        with self.assertRaisesRegex(LabError, 'increase'):
            compare_cutoffs(working, {'before': 6, 'after': 4})
        with self.assertRaisesRegex(LabError, 'sixty-four'):
            scan(working, {'first': 0, 'last': 100, 'step': 1})


    def test_revision_cannot_reduce_mass_along_one_clock(self):
        room = state()
        first = forecast(room['reports'], 4)
        second = {**first, 'cutoff': 6, 'certain': 2, 'eligible': False}
        with self.assertRaisesRegex(LabError, 'recedes'):
            compare_assays(room, [first, second])
        with self.assertRaisesRegex(LabError, 'thirty-two'):
            compare_assays(room, [first] * 33)
        second = {**first, 'cutoff': 6}
        official = compare_assays(room, [first, second])
        self.assertEqual(official['matches'], 1)
        self.assertEqual(official['points'][1]['submitted']['at_least'], '3/4')
        self.assertEqual(official['points'][1]['current']['at_least'], '1')

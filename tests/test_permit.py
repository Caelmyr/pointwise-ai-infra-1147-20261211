from unittest import TestCase
from lanterndesk.film import LabError
from lanterndesk.permit import (active, allocation, approve, bound_plan, choice, compare_with_active,
                               custody, estimated_pickup, handoff, options, permit_for_resume, plan,
                               plan_key, recorded_deadline, verify_activation)
from support import dispatch, record, state


class TestPermit(TestCase):
    def test_format_duration_and_cutoff(self):
        room = state()
        full, preview = plan(room, 'full'), plan(room, 'preview')
        self.assertEqual(full['film'], preview['film'])
        self.assertEqual((full['duration'], full['proof']['cutoff']), (5, 3))
        self.assertEqual((preview['duration'], preview['proof']['cutoff']), (3, 5))
        self.assertEqual(full['due'], preview['due'])
        with self.assertRaisesRegex(LabError, 'format'):
            plan(room, 'raw')

    def test_activation_checks_all_bindings(self):
        room = state()
        ticket = plan(room)
        self.assertEqual(approve(room, ticket), ticket)
        for overrides, reason in [({'film': 'b'}, 'another strip'), ({'lot': 'second'}, 'material'),
                                  ({'due': 7}, 'cutoff'), ({'duration': True}, 'between'),
                                  ({'duration': 4}, 'format')]:
            with self.subTest(overrides=overrides), self.assertRaisesRegex(LabError, reason):
                approve(room, {**ticket, **overrides})

    def test_activation_digest_is_stable(self):
        ticket = dispatch()
        reordered = dict(reversed(list(ticket.items())))
        self.assertEqual(plan_key(ticket), plan_key(reordered))
        self.assertNotEqual(plan_key(ticket), plan_key({**ticket, 'film': 'b'}))
        read = verify_activation(state(with_plan=True), reordered)
        self.assertTrue(read['active'])
        self.assertTrue(read['matches_lot'])
        self.assertEqual(read['report_count'], 2)
        self.assertEqual(read['digest'], plan_key(ticket))

    def test_choice_reserved_after_installation(self):
        open_box = state()
        self.assertTrue(all(row['available'] for row in options(open_box)['formats']))
        reserved = state(with_plan=True)
        self.assertTrue(choice(reserved, 'full')['selected'])
        self.assertFalse(choice(reserved, 'preview')['selected'])
        self.assertFalse(any(row['available'] for row in options(reserved)['formats']))
        other = compare_with_active(reserved, plan(reserved, 'preview'))
        self.assertFalse(other['matches'])
        self.assertEqual(set(other['different_fields']), {'format', 'duration', 'proof'})

    def test_custody_at_handoff(self):
        room = state(with_plan=True)
        self.assertIsNone(handoff(room)['started_at'])
        self.assertFalse(custody(room)['closed'])
        self.assertIsNone(recorded_deadline(room)['within_window'])
        room['receipt'] = record(at=8)
        self.assertTrue(custody(room)['closed'])
        self.assertTrue(recorded_deadline(room)['within_window'])
        room['receipt'] = record(at=9)
        self.assertFalse(recorded_deadline(room)['within_window'])
        self.assertFalse(bound_plan(state())['bound'])

    def test_reserve_occupancy_and_future_pickup(self):
        room = state(with_plan=True)
        marks = estimated_pickup(room, 4)['formats']
        self.assertEqual([row['finish'] for row in marks], [9, 7])
        self.assertEqual([row['within_window'] for row in marks], [False, True])
        self.assertEqual(active(room)['digest'], plan_key(bound_plan(room)['plan']))
        self.assertEqual(allocation(room)['exposure_budget'], 5)
        self.assertFalse(allocation(state())['reserved'])

    def test_resume_requires_paused_strip(self):
        room = state(with_plan=True)
        with self.assertRaisesRegex(LabError, 'not paused'):
            permit_for_resume(room)
        room['box'] = {'phase': 'dark', 'now': 3, 'wake': 0, 'spent': 1}
        self.assertIsNone(permit_for_resume(room))
        self.assertEqual(room['box']['spent'], 1)
        self.assertEqual(room['box']['phase'], 'dark')


    def test_valid_evidence_can_be_non_equivalent(self):
        room = state()
        ticket = plan(room)
        alternate_support = {**ticket['proof'], 'total': 8, 'certain': 7, 'possible': 7}
        self.assertTrue(alternate_support['eligible'])
        with self.assertRaisesRegex(LabError, 'current film and evidence'):
            approve(room, {**ticket, 'proof': alternate_support})
        self.assertIsNone(room['plan'])
        self.assertEqual(approve(room, ticket), ticket)

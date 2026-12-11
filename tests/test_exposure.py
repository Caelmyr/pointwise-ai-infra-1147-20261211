from unittest import TestCase
from lanterndesk.exposure import (awaken, collected_image, compare_receipt, contrast_at_pickup, cycles,
                                 delivery, expose, exposure_fraction, idle, light_again, pause_intervals,
                                 pickup_schedule, timing, work_left)
from lanterndesk.film import LabError
from support import record, state


class TestExposure(TestCase):
    def test_waking_is_a_real_observation(self):
        room = state()
        with self.assertRaisesRegex(LabError, 'plan'):
            awaken(room, 0)
        room['plan'] = state(with_plan=True)['plan']
        room['box'] = awaken(room, 2)
        self.assertEqual(room['box']['wake'], 2)
        self.assertEqual(room['box']['spent'], 0)
        with self.assertRaisesRegex(LabError, 'first wake'):
            awaken(room, 3)

    def test_lamp_toggles_preserve_progress(self):
        room = state(with_plan=True)
        room['box'] = awaken(room, 2)
        room['box'] = expose(room, 3)
        parked = idle(room, 1)
        self.assertEqual(parked, {'phase': 'dark', 'wake': 2, 'spent': 3, 'now': 6})
        room['box'] = parked
        with self.assertRaisesRegex(LabError, 'must be on'):
            expose(room, 1)
        room['box'] = light_again(room)
        self.assertEqual((room['box']['now'], room['box']['spent']), (6, 3))

    def test_only_full_planned_dose_creates_image(self):
        room = state(with_plan=True)
        room['box'] = awaken(room, 2)
        with self.assertRaisesRegex(LabError, 'underway'):
            idle(room, 1)
        room['box'] = expose(room, 4)
        with self.assertRaisesRegex(LabError, 'not ready'):
            delivery(room)
        with self.assertRaisesRegex(LabError, 'exceeds'):
            expose(room, 2)
        room['box'] = expose(room, 1)
        self.assertEqual(delivery(room), record())

    def test_elapsed_and_remaining_are_separate(self):
        room = state(with_plan=True)
        room['box'] = {'phase': 'dark', 'now': 6, 'wake': 2, 'spent': 3}
        times = timing(room)
        self.assertEqual((times['wall_since_wake'], times['lit_ticks'], times['dark_ticks']), (4, 3, 1))
        self.assertEqual(work_left(room)['remaining'], 2)
        self.assertEqual(pickup_schedule(room)['finish_if_continuous'], 8)
        self.assertTrue(pickup_schedule(room)['remaining_fits'])
        self.assertEqual(exposure_fraction(room)['fraction'], {'numerator': 3, 'denominator': 5})

    def test_receipt_replay_and_immutability_views(self):
        room = state(with_plan=True)
        document = record()
        with self.assertRaisesRegex(LabError, 'no pickup'):
            compare_receipt(room, document)
        room['receipt'] = document
        self.assertTrue(compare_receipt(room, document)['matches'])
        changes = compare_receipt(room, {**document, 'at': 8})
        self.assertTrue(changes['same_samples'])
        self.assertFalse(changes['same_stamp'])
        self.assertEqual(collected_image(room)['width'], 4)
        self.assertTrue(contrast_at_pickup(room, 208)['meets_level'])
        self.assertFalse(contrast_at_pickup(room, 209)['meets_level'])

    def test_lamp_event_accounting(self):
        room = state(with_plan=True)
        values = [('wake', awaken(room, 2))]
        room['box'] = values[-1][1]
        values.append(('expose', expose(room, 3)))
        room['box'] = values[-1][1]
        values.append(('pause', idle(room, 1)))
        events = [{'id': idx, 'verb': name, 'data': data} for idx, (name, data) in enumerate(values, 1)]
        report = cycles(events)
        self.assertEqual((report['elapsed_since_wake'], report['lit_ticks'], report['pauses']), (4, 3, 1))
        gap = pause_intervals(events)
        self.assertTrue(gap['open_pause'])
        self.assertEqual(gap['pauses'][0]['known_through'], 6)
        self.assertEqual(gap['dark_ticks'], 1)

    def test_impossible_physical_replay(self):
        wake = {'id': 1, 'verb': 'wake', 'data': {'phase': 'lit', 'now': 2, 'spent': 0}}
        step = {'id': 2, 'verb': 'expose', 'data': {'phase': 'ready', 'now': 3, 'spent': 5}}
        with self.assertRaisesRegex(LabError, 'elapsed clock'):
            cycles([wake, step])
        with self.assertRaisesRegex(LabError, 'durable phase'):
            cycles([{**wake, 'data': {**wake['data'], 'phase': 'dark'}}])
        with self.assertRaisesRegex(LabError, 'paused'):
            light_again(state(with_plan=True))

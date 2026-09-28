from __future__ import annotations

import unittest

from summarize_game_action_audit import (
    ALTERNATE_TOUCH, PAIRS, classify, emits_full_touch_cycle, summarize,
)


def sample() -> dict:
    cases = {
        key: {'pixels_from_idle': 0, 'sounds_added': {'4': 1}}
        for key in (*PAIRS, 'tap_touch', 'hold_touch',
                    'flick_touch_fast_right', *ALTERNATE_TOUCH)
    }
    reference = {
        'tap_a': 'tap_touch', 'tap_b': 'tap_touch',
        'hold_a': 'hold_touch', 'hold_b': 'hold_touch',
        'flick_x': 'flick_touch_fast_right',
        'flick_y': 'flick_touch_fast_right',
    }
    pairs = {
        key: {
            'touch_case': reference[key],
            'touch_response_pixels': 0,
            'button_response_pixels': 0,
            'button_touch_pixel_diff': 0,
            'same_sound_counts': True,
        }
        for key in PAIRS
    }
    return {'offset': 0, 'pairs': pairs, 'cases': cases}


class AuditReportTests(unittest.TestCase):
    def test_generic_audio_input_does_not_claim_action_response(self) -> None:
        self.assertEqual(classify(sample()), ([], [], []))

    def test_visible_equivalence_and_discrepancy_are_distinct(self) -> None:
        observation = sample()
        observation['pairs']['tap_a']['touch_response_pixels'] = 42
        observation['pairs']['tap_a']['button_response_pixels'] = 42
        observation['pairs']['flick_x']['button_response_pixels'] = 31
        observation['pairs']['flick_x']['button_touch_pixel_diff'] = 31
        observation['cases']['rub_touch']['pixels_from_idle'] = 56
        self.assertEqual(
            classify(observation),
            (['tap_a'], ['flick_x'], ['rub_touch']),
        )

    def test_partial_or_duplicate_runs_cannot_be_certified_as_all_games(self) -> None:
        record = {'tile': 22, 'game_id': 29, 'overlays': [65, 4, 0],
                  'samples': [sample()]}
        with self.assertRaisesRegex(ValueError, '50 game tiles'):
            summarize([record], require_all=True)
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            summarize([record, record])

    def test_pad_response_requires_same_tile_id_and_frame(self) -> None:
        record = {'tile': 22, 'game_id': 29, 'overlays': [65, 4, 0],
                  'samples': [sample()]}
        pad = {'tile': 22, 'game_id': 29, 'samples': [
            {'offset': 0, 'cases': {
                'idle': {'pixels_from_idle': 0},
                'pad_left': {'pixels_from_idle': 12},
                'pad_right': {'pixels_from_idle': 0},
            }},
        ]}
        self.assertIn('pad_left@0', summarize([record], pad_records=[pad]))
        pad['game_id'] = 30
        with self.assertRaisesRegex(ValueError, 'Invalid D-pad'):
            summarize([record], pad_records=[pad])

    def test_full_touch_cycle_checks_press_and_release_in_one_sample(self) -> None:
        observation = sample()
        observation['cases']['flick_x']['event_samples'] = [
            [1, 209, 97, 1, 1], [0, 209, 97, 0, 1],
        ]
        record = {'samples': [observation]}
        self.assertTrue(emits_full_touch_cycle(record, 'flick_x'))
        observation['cases']['flick_x']['event_samples'].pop()
        self.assertFalse(emits_full_touch_cycle(record, 'flick_x'))


if __name__ == '__main__':
    unittest.main()

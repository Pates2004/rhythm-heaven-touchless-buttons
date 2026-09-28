from __future__ import annotations

import unittest

from build_game_action_matrix import build_matrix
from fetch_reference_controls import control_types, game_pages, remix_components
from game_catalog import GAME_NAMES_BY_TILE, STAGE_GAMES, STAGE_TILES, tile_for


class GameActionMatrixTests(unittest.TestCase):
    def test_tile_map_has_50_distinct_campaign_games(self) -> None:
        self.assertEqual(len(STAGE_TILES), 10)
        self.assertEqual(len(GAME_NAMES_BY_TILE), 50)
        self.assertEqual(set(GAME_NAMES_BY_TILE), set(range(25)) | set(range(30, 55)))
        self.assertEqual(set(STAGE_TILES), set(STAGE_GAMES))
        self.assertEqual(tile_for(1, 1), 22)
        self.assertEqual(tile_for(3, 1), 23)
        self.assertEqual(tile_for(3, 2), 18)
        self.assertEqual(tile_for(11, 4), 49)
        self.assertIsNone(tile_for(7, 1))

    def test_reference_controls_include_hybrid_and_slide(self) -> None:
        self.assertEqual(
            control_types('==Controls==\n{{Controls|Aht=Fill|Art=Stop}}\n==More=='),
            ['hold', 'release'],
        )
        self.assertEqual(control_types('==Controls==\n{{Controls|T=Raise|S=Rub}}'),
                         ['slide', 'tap'])

    def test_reference_list_requires_all_51_entries(self) -> None:
        with self.assertRaisesRegex(ValueError, '51-game list'):
            game_pages('==[[Rhythm Games]]==\n<gallery>\n'
                       'Prologue DS Game.png|[[Game]]\n</gallery>\n'
                       '==Official Websites==')

    def test_remix_segments_are_unique_and_not_inferred_from_prose(self) -> None:
        page = ('==List of Games==\n<gallery>\n'
                'Screenshot A.png|[[Love Lizards]]\n'
                'Screenshot B.png|[[Crop Stomp]]\n'
                'Screenshot C.png|[[Love Lizards]]\n</gallery>\n'
                '==Results==\nScreenshot D.png|[[Airboarder]]')
        self.assertEqual(remix_components(page), ['Love Lizards', 'Crop Stomp'])

    def test_matrix_rejects_partial_or_mismatched_reports(self) -> None:
        with self.assertRaisesRegex(ValueError, '50 distinct'):
            build_matrix([], [])
        reference = [
            {'stage': stage, 'position': position + 1, 'name': name,
             'wiki_url': 'https://example.test/game',
             'documented_actions': (
                 ['slide', 'tap'] if name in ('Love Lizards', 'Love Lab')
                 else ['tap', 'hold', 'flick']
             ),
             **({'component_games': ['Built to Scale']}
                if name.startswith('Remix') else {})}
            for stage, names in STAGE_GAMES.items()
            for position, name in enumerate(names)
        ]
        reference.insert(30, {
            'stage': 7, 'position': 1, 'name': 'Airboarder',
            'wiki_url': 'https://example.test/airboarder',
            'documented_actions': ['tap', 'flick'],
        })
        cycles = {
            key: {'event_samples': [[1, x, y, 1, 1], [0, x, y, 0, 1]]}
            for key, x, y in (
                ('tap_a', 128, 96), ('tap_b', 128, 96),
                ('hold_a', 128, 96), ('hold_b', 128, 96),
                ('flick_x', 209, 97), ('flick_y', 209, 97),
            )
        }
        actions = [
            {'tile': tile, 'game_id': tile + 1,
             'samples': [{'cases': cycles}]}
            for tile in GAME_NAMES_BY_TILE
        ]
        self.assertEqual(len(reference), 51)
        self.assertEqual(len(actions), 50)
        report = build_matrix(reference, actions)
        self.assertEqual(report.count('| Unverified |'), 50)
        self.assertIn('Love Lizards, Love Lab', report)
        self.assertIn('Airboarder', report)
        self.assertIn('Remix 10', report)
        actions[0] = {**actions[0], 'tile': actions[1]['tile']}
        with self.assertRaisesRegex(ValueError, '50 distinct'):
            build_matrix(reference, actions)


if __name__ == '__main__':
    unittest.main()

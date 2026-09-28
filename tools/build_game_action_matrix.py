from __future__ import annotations

import argparse
import json
from pathlib import Path

from game_catalog import GAME_NAMES_BY_TILE, STAGE_TILES, tile_for
from summarize_game_action_audit import emits_full_touch_cycle


def build_matrix(reference: list[dict], samples: list[dict]) -> str:
    by_tile = {entry['tile']: entry for entry in samples}
    if len(by_tile) != len(samples) or set(by_tile) != set(GAME_NAMES_BY_TILE):
        raise ValueError('Expected exactly 50 distinct sampled game tiles')
    if len(reference) != 51 or len({(r['stage'], r['position']) for r in reference}) != 51:
        raise ValueError('Expected 51 distinct reference games (including Airboarder)')

    lines = [
        '# Required minigame actions: evidence matrix', '',
        'In-game titles and game IDs: two description montages captured from the',
        'current US ROM (`game_descriptions_0.png` and `_1.png`).',
        'Action names: external Rhythm Heaven Wiki Controls sections, linked below;',
        'these are reference descriptions, NOT observed successful judgments.',
        'The existing audit sampled two frames per tile, not each scored note.',
        'A dispatched touch cycle can still miss the timing, position or movement',
        'required to receive credit. No row in this matrix has a certified clear.',
        '',
        '| Stage | Tile | Game (ID) | Reference actions | Input observation | Scored action |',
        '| ---: | ---: | --- | --- | --- | --- |',
    ]
    missing_slide = []
    remixes = []
    for game in reference:
        stage, position = game['stage'], game['position']
        tile = tile_for(stage, position)
        actions = game['documented_actions']
        if tile is None:
            if stage != 7 or position != 1:
                raise ValueError('Only Airboarder may be absent from the tile grid')
            lines.append('| 7 | - | [Airboarder]({}) | {} | Outside the 50-tile grid | Not tested |'.format(
                game['wiki_url'], ', '.join(actions),
            ))
            continue
        record = by_tile[tile]
        if record.get('error') or not record['samples']:
            raise ValueError('Missing in-game evidence for tile {}'.format(tile))
        if GAME_NAMES_BY_TILE[tile].replace('-', '').replace(' ', '').lower() != (
            game['name'].replace('-', '').replace(' ', '').replace(chr(39), '').lower()
        ):
            raise ValueError('Title mismatch at tile {}: {}'.format(tile, game['name']))
        if not all(emits_full_touch_cycle(record, key) for key in (
            'tap_a', 'tap_b', 'hold_a', 'hold_b', 'flick_x', 'flick_y',
        )):
            raise ValueError('Input cycle missing from tile {}'.format(tile))
        if game['name'].startswith('Remix '):
            if not game.get('component_games'):
                raise ValueError('Missing remix segments for {}'.format(game['name']))
            remixes.append(game['name'])
        if 'slide' in actions:
            missing_slide.append(game['name'])
        note = 'Tap/hold/release/flick dispatched at sampled frames'
        if 'slide' in actions:
            note += '; no face-button slide mapping'
        if game.get('component_games'):
            note += '; {} component games, no segment judgments'.format(
                len(game['component_games'])
            )
        lines.append('| {} | {} | [{}]({}) ({}) | {} | {} | Unverified |'.format(
            stage, tile, game['name'], game['wiki_url'], record['game_id'],
            ', '.join(actions) or 'Not documented', note,
        ))

    if sum(len(row) for row in STAGE_TILES.values()) != 50:
        raise ValueError('Invalid stage-to-tile mapping')
    lines.extend([
        '',
        '50 campaign tiles have a verified input-dispatch path, but 0 of 50',
        'have every required scored note verified. Airboarder is a separate',
        'stage-7 sequence, not covered by the 50 tile samples.',
        'Games with a documented slide action but no face-button slide gesture: {}.'.format(
            ', '.join(missing_slide)
        ),
        'All {} remixes have constituent games listed in the reference;'.format(
            len(remixes)
        ),
        'their action lists are unions, not proof that each segment was scored.',
        'Additional non-campaign modes (e.g. Guitar Lessons, endless games)',
        'require their own gameplay judgment audit. A Rockers 2 note bend',
        'has visible A-then-R/touch-then-R parity, but no scored bend proof.',
        '',
    ])
    return '\n'.join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Compare verified tile identities with external action references.'
    )
    parser.add_argument('reference', type=Path)
    parser.add_argument('sampled_actions', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    text = build_matrix(
        json.loads(args.reference.read_text(encoding='utf-8')),
        json.loads(args.sampled_actions.read_text(encoding='utf-8')),
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(text, encoding='utf-8')
    print('Wrote {} with 50 sampled games and Airboarder.'.format(args.output))


if __name__ == '__main__':
    main()

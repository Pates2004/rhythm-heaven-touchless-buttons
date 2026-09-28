from __future__ import annotations

import argparse
import json
from pathlib import Path

from game_catalog import GAME_NAMES_BY_TILE
from test_natural_game_entries import GAME_INDICES


PAIRS = ('tap_a', 'tap_b', 'hold_a', 'hold_b', 'flick_x', 'flick_y')
ALTERNATE_TOUCH = (
    'flick_touch_left', 'flick_touch_up', 'flick_touch_down', 'rub_touch',
)
IDENTIFIED_GAMES = GAME_NAMES_BY_TILE


def classify(sample: dict) -> tuple[list[str], list[str], list[str]]:
    matched = []
    mismatched = []
    for key in PAIRS:
        pair = sample['pairs'][key]
        observed = bool(
            pair['touch_response_pixels'] or pair['button_response_pixels']
        )
        if not observed:
            continue
        if not pair['button_touch_pixel_diff'] and pair['same_sound_counts']:
            matched.append(key)
        else:
            mismatched.append(key)
    alternate = [
        key for key in ALTERNATE_TOUCH
        if sample['cases'][key]['pixels_from_idle']
    ]
    return matched, mismatched, alternate


def emits_full_touch_cycle(record: dict, name: str) -> bool:
    flick = name.startswith('flick_')
    for sample in record['samples']:
        events = sample['cases'][name].get('event_samples', [])
        pressed = any(
            event[0] == 1 and event[3] == 1
            and ((event[1] >= 159 and event[2] == 97) if flick
                 else (event[1], event[2]) == (128, 96))
            for event in events
        )
        released = any(
            event[0] == 0 and event[3] == 0
            and (event[1], event[2]) == ((209, 97) if flick else (128, 96))
            for event in events
        )
        if pressed and released:
            return True
    return False


def summarize(
    records: list[dict], require_all: bool = False,
    pad_records: list[dict] | None = None,
) -> str:
    indices = [record['tile'] for record in records]
    if len(set(indices)) != len(indices) or not set(indices) <= set(GAME_INDICES):
        raise ValueError('Duplicate or invalid game tiles in the audit')
    if require_all and set(indices) != set(GAME_INDICES):
        raise ValueError('The audit does not cover all 50 game tiles')
    pad_by_tile = {}
    if pad_records is not None:
        pad_by_tile = {record['tile']: record for record in pad_records}
        if len(pad_by_tile) != len(pad_records) or set(pad_by_tile) != set(indices):
            raise ValueError('D-pad and action reports must cover the same tiles')
    lines = [
        '# Minigame action sampling',
        '',
        'This is a frame-sampled emulator audit, not a clear or Perfect test.',
        'Game IDs and overlays are read from the running US completed-save ROM.',
        'A same-frame match is an input equivalence observation, not a scored note.',
        'Blank responses do not prove that an action is unnecessary or unsupported.',
        '',
        '| Tile | Identified game | Game ID | Overlay | Same-frame visual match | Visual or audio difference | Other touch visuals | D-pad visuals |',
        '| ---: | --- | ---: | ---: | --- | --- | --- | --- |',
    ]
    totals = {'matched': 0, 'mismatched': 0, 'no_response': 0,
              'pad_response': 0, 'errors': 0}
    input_cycles = {name: 0 for name in PAIRS}
    for record in sorted(records, key=lambda item: item['tile']):
        if record.get('error'):
            totals['errors'] += 1
            lines.append('| {} | ? | ? | ? | error | {} | ? | ? |'.format(
                record['tile'], record['error'].replace('|', '/'),
            ))
            continue
        pad = pad_by_tile.get(record['tile'])
        if pad is not None and (
            pad.get('error') or pad.get('game_id') != record['game_id']
            or [sample['offset'] for sample in pad['samples']]
               != [sample['offset'] for sample in record['samples']]
        ):
            raise ValueError('Invalid D-pad samples for tile {}'.format(record['tile']))
        for name in PAIRS:
            if emits_full_touch_cycle(record, name):
                input_cycles[name] += 1
            elif require_all:
                raise ValueError('Missing {} touch cycle on tile {}'.format(
                    name, record['tile']
                ))
        matched, mismatched, alternate = [], [], []
        for sample in record['samples']:
            good, bad, other = classify(sample)
            matched.extend('{}@{}'.format(key, sample['offset']) for key in good)
            mismatched.extend('{}@{}'.format(key, sample['offset']) for key in bad)
            alternate.extend('{}@{}'.format(key, sample['offset']) for key in other)
        totals['matched'] += len(matched)
        totals['mismatched'] += len(mismatched)
        totals['no_response'] += not (matched or mismatched or alternate)
        pad_visible = []
        if pad is not None:
            for sample in pad['samples']:
                pad_visible.extend('{}@{}'.format(name, sample['offset'])
                                   for name, details in sample['cases'].items()
                                   if name.startswith('pad_')
                                   and details['pixels_from_idle'])
            totals['pad_response'] += bool(pad_visible)
        overlays = [n for n in record['overlays'] if n != 0]
        overlay = overlays[1] if len(overlays) > 1 else (overlays[0] if overlays else '?')
        lines.append('| {} | {} | {} | {} | {} | {} | {} | {} |'.format(
            record['tile'], IDENTIFIED_GAMES.get(record['tile'], '-'),
            record['game_id'], overlay,
            ', '.join(matched) or '-', ', '.join(mismatched) or '-',
            ', '.join(alternate) or '-',
            ', '.join(pad_visible) or ('-' if pad is not None else 'not sampled'),
        ))
    lines.extend([
        '',
        'Sampled {} of 50 tiles; {} button/touch response matches, {} observable differences, '
        '{} tiles with no visible sampled response and {} test errors.'.format(
            len(records), totals['matched'], totals['mismatched'],
            totals['no_response'], totals['errors'],
        ),
        'The initial entry may be a tutorial, transition or playable chart. '
        'Every pair must be tested at a valid note window and checked against '
        'the game judgment before being called a supported required action.',
        'Audio-only cues are in the JSON, but not counted as action responses: '
        'a generic input sound is not a rhythm judgment.',
        'Full synthetic press/release input cycles by case: {}. These are input '
        'dispatches, not scored note judgments.'.format(', '.join(
            '{}={}/{}'.format(name, count, len(records))
            for name, count in input_cycles.items()
        )),
        'Visible D-pad effects were sampled on {} tiles; {} tiles had a D-pad '
        'effect at the sampled frames.'.format(
            len(pad_by_tile), totals['pad_response']
        ),
        'X and Y both synthesize a rightward flick; A and B both synthesize a '
        'center tap/hold/release. The patch does not synthesize reverse, vertical '
        'or rubbing gestures with these four buttons. D-pad input was sampled '
        'for visual effects, not scored judgments. All game-specific score '
        'outcomes still need verification.',
        '',
    ])
    return '\n'.join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description='Summarize frame-sampled action evidence.')
    parser.add_argument('report', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--require-all', action='store_true')
    parser.add_argument('--pad-report', type=Path)
    args = parser.parse_args()
    records = json.loads(args.report.read_text(encoding='utf-8'))
    pad_records = (json.loads(args.pad_report.read_text(encoding='utf-8'))
                   if args.pad_report else None)
    summary = summarize(records, args.require_all, pad_records)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(summary, encoding='utf-8')
    print(summary.splitlines()[-7:])


if __name__ == '__main__':
    main()

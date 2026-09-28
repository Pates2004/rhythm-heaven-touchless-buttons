from __future__ import annotations

import argparse
import json
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from probe_game_action_effects import perform
from test_button_flow import identify_overlay, run_frames


GAME_RAM_START = 0x02260000
GAME_RAM_END = 0x02300000
CASES = (
    ('idle', None),
    ('tap_a', ('tap_a', 'button', Keys.KEY_A, 2)),
    ('tap_touch', ('tap_touch', 'touch', (127, 95), 2)),
    ('hold_a', ('hold_a', 'button', Keys.KEY_A, 32)),
    ('hold_touch', ('hold_touch', 'touch', (127, 95), 32)),
    ('flick_x', ('flick_x', 'button', Keys.KEY_X, 18)),
    ('flick_touch', ('flick_touch', 'fast_flick', (208, 96), 4)),
    ('flick_left', ('flick_left', 'flick', (47, 97), 18)),
    ('rub_touch', ('rub_touch', 'rub', None, 8)),
)


def word_changes(baseline: bytes, sample: bytes, start: int) -> list[dict]:
    if len(baseline) != len(sample) or len(baseline) % 4:
        raise ValueError('Snapshots must be equally sized, aligned word arrays')
    return [
        {'address': start + offset,
         'idle': int.from_bytes(baseline[offset:offset + 4], 'little'),
         'action': int.from_bytes(sample[offset:offset + 4], 'little')}
        for offset in range(0, len(baseline), 4)
        if baseline[offset:offset + 4] != sample[offset:offset + 4]
    ]


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Find candidate action-dependent RAM changes; not a score proof.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('game_state', type=Path)
    parser.add_argument('--offset', type=int, default=590)
    parser.add_argument('--duration', type=int, default=120)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.offset < 0 or args.duration < 48:
        parser.error('Offset must be nonnegative and duration at least 48 frames')

    rom = args.rom.resolve()
    state = args.game_state.resolve()
    snapshots = {}
    overlays = {}
    emu = DeSmuME()
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        for name, gesture in CASES:
            emu.savestate.load_file(str(state))
            emu.volume_set(0)
            run_frames(emu, args.offset)
            if gesture is None:
                run_frames(emu, args.duration)
            else:
                perform(emu, gesture, args.duration)
            assert emu.is_running(), f'Emulator stopped during {name}'
            overlays[name] = identify_overlay(emu, rom)[:2]
            snapshots[name] = bytes(
                emu.memory.unsigned[GAME_RAM_START:GAME_RAM_END]
            )
            print(f'{name}: overlay={overlays[name]}', flush=True)
    finally:
        emu.volume_set(0)
        emu.destroy()

    baseline = snapshots['idle']
    differences = {
        name: word_changes(baseline, memory, GAME_RAM_START)
        for name, memory in snapshots.items() if name != 'idle'
    }
    result = {
        'offset': args.offset, 'duration': args.duration,
        'region': [GAME_RAM_START, GAME_RAM_END],
        'overlays': overlays,
        'differences_from_idle': differences,
        'matched_pairs': {
            button: snapshots[button] == snapshots[touch]
            for button, touch in (
                ('tap_a', 'tap_touch'), ('hold_a', 'hold_touch'),
                ('flick_x', 'flick_touch')
            )
        },
        'warning': 'A memory difference is not necessarily a hit or a scored note.',
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print('changed_words=' + str({
        name: len(changes) for name, changes in differences.items()
    }), flush=True)
    print('matched_pairs=' + str(result['matched_pairs']), flush=True)


if __name__ == '__main__':
    main()

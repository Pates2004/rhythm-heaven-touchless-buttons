from __future__ import annotations

import argparse
import json
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from probe_game_action_effects import GESTURES, PAIRS, audit_state
from test_button_flow import changed_pixels, identify_overlay, press, run_frames
from test_natural_game_entries import (
    CURSOR_INDEX, GAME_INDICES, GAME_SELECT_UPDATE, TILE_VTABLE, word,
)


def open_game(emu: DeSmuME, rom: Path, state: Path, target: int) -> dict:
    scene = [0]
    emu.memory.register_exec(
        GAME_SELECT_UPDATE,
        lambda _address, _size: scene.__setitem__(
            0, emu.memory.register_arm9.r0 & 0xFFFFFFFF
        ),
    )
    emu.savestate.load_file(str(state))
    emu.volume_set(0)
    run_frames(emu, 4)
    assert scene[0] and 18 in {i for _, i in identify_overlay(emu, rom)}
    if word(emu, scene[0] + 0x118C):
        press(emu, Keys.KEY_B, hold=8, after=240)
        assert not word(emu, scene[0] + 0x118C)

    tile = word(emu, scene[0] + 0xBE8 + target * 4)
    assert tile and word(emu, tile) == TILE_VTABLE and word(emu, tile + 8)
    game_id = word(emu, tile + 0x98)
    for _ in range(55):
        if word(emu, CURSOR_INDEX) == target:
            break
        press(emu, Keys.KEY_RIGHT, hold=2, after=16)
    else:
        raise AssertionError('The D-pad did not reach tile {}'.format(target))

    before = emu.screenshot()
    press(emu, Keys.KEY_A, hold=8, after=180)
    assert word(emu, scene[0] + 0x118C) == 1
    press(emu, Keys.KEY_A, hold=8, after=360)
    for _ in range(60):
        overlays = {i for _, i in identify_overlay(emu, rom)[:2]}
        if 18 not in overlays and changed_pixels(before, emu.screenshot()):
            break
        run_frames(emu, 30)
    else:
        raise AssertionError('Game {} did not render'.format(target))

    run_frames(emu, 240)
    for _ in range(15):
        overlays = {i for _, i in identify_overlay(emu, rom)[:2]}
        if 18 not in overlays and emu.screenshot().getbbox():
            break
        run_frames(emu, 120)
    else:
        raise AssertionError('Game {} did not become visible'.format(target))
    before_select = emu.screenshot()
    # Select only activates the original Skip widget when the scene has one.
    press(emu, Keys.KEY_SELECT, hold=8, after=30)
    return {
        'tile': target,
        'game_id': game_id,
        'overlays': [i for _, i in identify_overlay(emu, rom)[:3]],
        'pixels_after_select': changed_pixels(before_select, emu.screenshot()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Sample button and real-touch actions in all naturally unlocked games.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('game_select_state', type=Path)
    parser.add_argument('--indices', type=int, nargs='+', default=GAME_INDICES)
    parser.add_argument('--offsets', type=int, nargs='+', default=[0, 590])
    parser.add_argument('--duration', type=int, default=120)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--scratch-state', type=Path, required=True)
    parser.add_argument('--pad-only', action='store_true',
                        help='Sample the four preserved Touchless D-pad actions.')
    args = parser.parse_args()
    if not args.indices or len(set(args.indices)) != len(args.indices):
        parser.error('Pass distinct game indices')
    if any(index not in GAME_INDICES for index in args.indices):
        parser.error('All indices must be game tiles in the completed save')
    if not args.offsets or min(args.offsets) < 0 or args.duration < 48:
        parser.error('Offsets must be nonnegative; duration must be at least 48')

    rom = args.rom.resolve()
    game_select_state = args.game_select_state.resolve()
    output = args.output.resolve()
    scratch_state = args.scratch_state.resolve()
    if not game_select_state.is_file():
        parser.error('A current-build Game Select state is required')
    if output == scratch_state or scratch_state == game_select_state:
        parser.error('The disposable state must not overwrite an input or report')
    prepared_state = scratch_state.with_name(scratch_state.stem + '_offset.dst')
    output.parent.mkdir(parents=True, exist_ok=True)
    scratch_state.parent.mkdir(parents=True, exist_ok=True)
    gestures = (
        tuple(gesture for gesture in GESTURES if gesture[0].startswith('pad_'))
        if args.pad_only else GESTURES
    )

    emu = DeSmuME()
    results = []
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        for target in args.indices:
            try:
                record = open_game(emu, rom, game_select_state, target)
                emu.savestate.save_file(str(scratch_state))
                record['samples'] = [
                    audit_state(emu, rom, scratch_state, offset, args.duration,
                                prepared_state, gestures=gestures,
                                comparisons=() if args.pad_only else PAIRS)
                    for offset in args.offsets
                ]
                assert emu.is_running()
                print('tile={} id={} samples={} OK'.format(
                    target, record['game_id'], len(record['samples'])
                ), flush=True)
            except (AssertionError, ValueError, RuntimeError) as exc:
                record = {'tile': target, 'error': repr(exc)}
                print('tile={} ERROR {}'.format(target, exc), flush=True)
            results.append(record)
            # Keep progress if a later game or the emulator fails.
            temporary = output.with_suffix(output.suffix + '.tmp')
            temporary.write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
            temporary.replace(output)
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()

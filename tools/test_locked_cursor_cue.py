from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import identify_overlay, press, run_frames


GAME_SELECT_UPDATE = 0x0228ACAC
CURSOR_INDEX = 0x0228F20C
TILE_VTABLE = 0x0228D3E0
GAME_INDICES = tuple(range(25)) + tuple(range(30, 55))
NATIVE_CUES = {0x35}


def word(emu: DeSmuME, address: int) -> int:
    return emu.memory.unsigned.read_long(address) & 0xFFFFFFFF


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Check visible locked games on a real, partially unlocked save.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('savestate', type=Path)
    parser.add_argument('--require-locked', action='store_true')
    args = parser.parse_args()

    rom = args.rom.resolve()
    emu = DeSmuME()
    scene = [0]
    sounds: list[int] = []
    pitches: list[int] = []
    measuring = [False]
    try:
        emu.open(str(rom))
        emu.volume_set(0)

        def capture_scene(_address: int, _size: int) -> None:
            scene[0] = emu.memory.register_arm9.r0 & 0xFFFFFFFF

        def capture_sound(_address: int, _size: int) -> None:
            if measuring[0]:
                sounds.append(emu.memory.register_arm9.r1 & 0xFFFFFFFF)

        def capture_pitch(_address: int, _size: int) -> None:
            if measuring[0]:
                pitches.append(emu.memory.register_arm9.r1 & 0xFFFFFFFF)

        emu.memory.register_exec(GAME_SELECT_UPDATE, capture_scene)
        emu.memory.register_exec(0x0200C320, capture_sound)
        emu.memory.register_exec(0x0200C4D0, capture_pitch)
        emu.savestate.load_file(str(args.savestate.resolve()))
        emu.volume_set(0)
        run_frames(emu, 4)
        assert scene[0] and 18 in {i for _, i in identify_overlay(emu, rom)}
        if word(emu, scene[0] + 0x118C):
            press(emu, Keys.KEY_B, hold=8, after=240)
            assert word(emu, scene[0] + 0x118C) == 0

        locked = []
        for index in GAME_INDICES:
            tile = word(emu, scene[0] + 0xBE8 + 4 * index)
            if word(emu, tile) == TILE_VTABLE and word(emu, tile + 0x90):
                if not word(emu, tile + 8):
                    locked.append(index)
        if not locked:
            if args.require_locked:
                raise AssertionError('The save has no selectable locked games')
            print('locked_cursor_cue=not_exercised no selectable locked games in this save')
            return

        for target in locked:
            emu.savestate.load_file(str(args.savestate.resolve()))
            emu.volume_set(0)
            run_frames(emu, 4)
            if word(emu, scene[0] + 0x118C):
                press(emu, Keys.KEY_B, hold=8, after=240)

            # Start at the side items to ensure a cursor sound for tile zero.
            for _ in range(11):
                if 25 <= word(emu, CURSOR_INDEX) <= 28:
                    break
                press(emu, Keys.KEY_LEFT, hold=4, after=24)
            else:
                raise AssertionError('The side items were not reachable')

            column = target % 5 + (5 if target >= 30 else 0)
            row = (target - 30) // 5 if target >= 30 else target // 5
            for _ in range(column + 1):
                sounds.clear()
                pitches.clear()
                measuring[0] = True
                press(emu, Keys.KEY_RIGHT, hold=4, after=24)
                measuring[0] = False
            for _ in range(5):
                current = word(emu, CURSOR_INDEX)
                current_row = ((current - 30) // 5 if current >= 30
                               else current // 5)
                if current_row == row:
                    break
                sounds.clear()
                pitches.clear()
                measuring[0] = True
                press(emu, Keys.KEY_DOWN if current_row < row else Keys.KEY_UP,
                      hold=4, after=24)
                measuring[0] = False
            assert word(emu, CURSOR_INDEX) == target, (
                f'Locked game {target} was not reachable spatially'
            )

            tile = word(emu, scene[0] + 0xBE8 + 4 * target)
            assert word(emu, tile + 0x90) and not word(emu, tile + 8)
            assert NATIVE_CUES.intersection(sounds) and 0xFFFFFFC0 in pitches, (
                f'No distinct locked cursor cue at {target}: '
                f'sounds={sounds}, pitches={pitches}'
            )
            assert 0x40 not in pitches, 'A locked game received the Perfect cue'
            sounds.clear()
            measuring[0] = True
            press(emu, Keys.KEY_A, hold=8, after=60)
            measuring[0] = False
            assert 0x36 in sounds, f'No reject cue at locked game {target}'
            assert not word(emu, scene[0] + 0x118C)
            assert word(emu, CURSOR_INDEX) == target
            assert 18 in {i for _, i in identify_overlay(emu, rom)}
            assert emu.is_running()
            print(f'locked_tile={target} cursor_pitch=-0x40 accept=rejected')
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()

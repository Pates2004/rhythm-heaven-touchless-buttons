from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import changed_pixels, identify_overlay, press, run_frames


CURSOR_INDEX = 0x0228F20C
GAME_SELECT_UPDATE = 0x0228ACAC


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Verify one D-pad press can leave a game description and navigate.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('state', type=Path,
                        help='Fresh Game Select state with a game description open')
    args = parser.parse_args()
    emu = DeSmuME()
    scene = [0]
    sounds: list[int] = []
    started: list[int] = []
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)
        emu.memory.register_exec(
            GAME_SELECT_UPDATE,
            lambda _address, _size: scene.__setitem__(
                0, emu.memory.register_arm9.r0 & 0xffffffff
            ),
        )
        emu.memory.register_exec(
            0x0200C320,
            lambda _address, _size: sounds.append(
                emu.memory.register_arm9.r1 & 0xffffffff
            ),
        )
        emu.memory.register_exec(
            0x0202A14C,
            lambda _address, _size: started.append(sounds[-1]) if sounds else None,
        )
        mem = emu.memory.unsigned

        def load() -> None:
            emu.savestate.load_file(str(args.state.resolve()))
            emu.volume_set(0)
            scene[0] = 0
            run_frames(emu, 25)
            assert 0x02000000 <= scene[0] < 0x02400000
            assert mem.read_long(scene[0] + 0x118C) == 1, (
                'Fixture must be at the open Game Select description'
            )
            sounds.clear()
            started.clear()

        for hold in (1, 8):
            for direction in (Keys.KEY_RIGHT, Keys.KEY_DOWN, Keys.KEY_LEFT, Keys.KEY_UP):
                load()
                press(emu, Keys.KEY_B, hold=8, after=240)
                assert mem.read_long(scene[0] + 0x118C) == 0
                press(emu, direction, hold=hold, after=240)
                expected = mem.read_long(CURSOR_INDEX)
                expected_cue = 0x29 if expected in range(25, 29) else 0x35
                expected_sounds = list(sounds)

                load()
                before = emu.screenshot()
                press(emu, direction, hold=hold, after=320)
                actual = mem.read_long(CURSOR_INDEX)
                assert mem.read_long(scene[0] + 0x118C) == 0, (
                    'D-pad did not close the description', direction, hold
                )
                assert actual == expected, (direction, hold, actual, expected, sounds)
                assert changed_pixels(before, emu.screenshot()) > 0, (
                    'Game Select did not visibly leave the description', direction, hold
                )
                assert 0x37 in started, (
                    'Description closed without its native sound', direction, started
                )
                if expected_cue in expected_sounds:
                    assert expected_cue in started, (
                        'D-pad movement did not start its sound', direction, sounds, started
                    )
                else:
                    assert 0x35 not in sounds and 0x29 not in sounds, (
                        'Boundary produced a cursor sound', direction, sounds
                    )
                print(f'description_direction={direction} hold={hold} cursor={actual} '
                      f'sounds={[hex(sound) for sound in sounds]}', flush=True)
                assert emu.is_running()

        load()
        press(emu, Keys.KEY_B, hold=8, after=320)
        assert mem.read_long(scene[0] + 0x118C) == 0
        assert 18 in {overlay for _, overlay in identify_overlay(emu, args.rom)}
        assert 0x35 not in sounds and 0x29 not in sounds

        load()
        press(emu, Keys.KEY_A, hold=8, after=360)
        assert 18 not in {overlay for _, overlay in identify_overlay(emu, args.rom)}, (
            'A did not confirm the original description'
        )
        assert emu.is_running()
        print('description_a=entered_game b=closed_without_moving', flush=True)
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()

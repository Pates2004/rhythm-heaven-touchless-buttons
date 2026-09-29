from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import press, run_frames


CASES = {
    'cafe': (0x02287F58, 4),
    'medal': (0x02287A64, 4),
    'signup': (0x02287DD4, 1),
    'medal-list': (0x022887F0, 5),
    'reading': (0x022884B0, None),
    'music': (0x022884B0, None),
}
GAME_LISTS = {'medal-list'}


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Check single-axis menus, silent boundaries and title-only A+B.'
    )
    parser.add_argument('rom', type=Path)
    for name in CASES:
        parser.add_argument('--' + name, type=Path)
    args = parser.parse_args()

    emu = DeSmuME()
    scene = [0]
    sounds: list[int] = []
    callbacks: list[int] = []
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)

        def capture_scene(_address: int, _size: int) -> None:
            scene[0] = emu.memory.register_arm9.r0 & 0xFFFFFFFF

        def capture_sound(_address: int, _size: int) -> None:
            sounds.append(emu.memory.register_arm9.r1 & 0xFFFFFFFF)

        def capture_callback(address: int, _size: int) -> None:
            callbacks.append(address)

        for address in {update for update, _ in CASES.values()}:
            emu.memory.register_exec(address, capture_scene)
        emu.memory.register_exec(0x0200C320, capture_sound)
        for address in (0x02285F24, 0x02288C04, 0x02287FAC,
                        0x02288970):
            emu.memory.register_exec(address, capture_callback)

        for name, (_update, last) in CASES.items():
            state = getattr(args, name.replace('-', '_'))
            if state is None:
                continue
            emu.savestate.load_file(str(state.resolve()))
            emu.volume_set(0)
            scene[0] = 0
            run_frames(emu, 8)
            assert 0x02000000 <= scene[0] < 0x02400000, name

            def direction(key: int, moves: bool) -> None:
                sounds.clear()
                press(emu, key, hold=4, after=24)
                cue = 0x35 if name in GAME_LISTS else 0x29
                cursor_cues = [sound for sound in sounds if sound in (0x29, 0x35)]
                assert cursor_cues == ([cue] if moves else []), (
                    name, key, moves, sounds
                )
                assert emu.is_running(), (name, 'Emulator stopped')

            callbacks.clear()
            sounds.clear()
            press(emu, Keys.KEY_A, Keys.KEY_B, hold=8, after=32)
            assert not callbacks and not {0x29, 0x35}.intersection(sounds), (
                name, 'A+B activated a menu item', callbacks, sounds
            )
            for key in (Keys.KEY_UP, Keys.KEY_LEFT, Keys.KEY_RIGHT):
                direction(key, False)
            direction(Keys.KEY_DOWN, True)
            direction(Keys.KEY_LEFT, False)
            direction(Keys.KEY_RIGHT, False)
            direction(Keys.KEY_UP, True)
            direction(Keys.KEY_UP, False)

            if last is not None:
                for _ in range(last):
                    direction(Keys.KEY_DOWN, True)
                direction(Keys.KEY_DOWN, False)
                direction(Keys.KEY_RIGHT, False)
                for _ in range(last):
                    direction(Keys.KEY_UP, True)
                direction(Keys.KEY_UP, False)
            print(f'{name}=single_axis bounded chord_ignored')
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()

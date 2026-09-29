from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import changed_pixels, press, run_frames


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Check save-slot boundaries, A selection and title-only A+B.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('empty_slots', type=Path)
    parser.add_argument('occupied_options', type=Path)
    args = parser.parse_args()

    emu = DeSmuME()
    scene = [0]
    sounds: list[int] = []
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)
        emu.memory.register_exec(
            0x02288290,
            lambda _address, _size: scene.__setitem__(
                0, emu.memory.register_arm9.r0 & 0xffffffff
            ),
        )
        emu.memory.register_exec(
            0x0200c320,
            lambda _address, _size: sounds.append(
                emu.memory.register_arm9.r1 & 0xffffffff
            ),
        )
        memory = emu.memory.unsigned

        def load(state: Path) -> None:
            emu.savestate.load_file(str(state.resolve()))
            emu.volume_set(0)
            scene[0] = 0
            run_frames(emu, 25)
            sounds.clear()
            assert 0x02000000 <= scene[0] < 0x02400000

        def mode() -> int:
            return memory.read_long(scene[0] + 0xbb4)

        def cursor() -> int:
            return memory.read_long(scene[0] + 0xc60)

        for label, state in (('new', args.empty_slots),
                             ('occupied', args.occupied_options)):
            def slots() -> None:
                load(state)
                if label == 'occupied':
                    assert mode() == 3
                    press(emu, Keys.KEY_B, hold=8, after=180)
                assert mode() == 0 and cursor() == 0
                sounds.clear()

            slots()
            for key in (Keys.KEY_LEFT, Keys.KEY_UP, Keys.KEY_RIGHT):
                press(emu, key, hold=8, after=35)
                assert cursor() == 0 and 0x29 not in sounds
            for expected in (1, 2):
                press(emu, Keys.KEY_DOWN, hold=8, after=35)
                assert cursor() == expected and sounds[-1] == 0x29
            sounds.clear()
            for key in (Keys.KEY_RIGHT, Keys.KEY_DOWN, Keys.KEY_LEFT):
                press(emu, key, hold=8, after=35)
                assert cursor() == 2 and 0x29 not in sounds

            slots()
            before = emu.screenshot()
            press(emu, Keys.KEY_A, hold=8, after=240)
            expected_mode = 4 if label == 'new' else 3
            assert mode() == expected_mode and 0x24 in sounds, (
                f'{label} save A did not open the expected menu: {mode()}/{sounds}'
            )
            assert changed_pixels(before, emu.screenshot()) > 0, (
                f'{label} save A made no visible change'
            )

            slots()
            for hold in (1, 8, 24):
                press(emu, Keys.KEY_A, Keys.KEY_B, hold=hold, after=120)
                assert mode() == 0 and cursor() == 0, (
                    f'{label} save A+B changed the menu on hold {hold}'
                )
                assert not any(cue in sounds for cue in (0x23, 0x24, 0x3b)), (
                    f'{label} save A+B played a menu/title cue: {sounds}'
                )
                sounds.clear()
            print(f'{label}_slots=bounded a=visible_confirm ab=ignored')
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()

from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import identify_overlay, press, run_frames


TITLE_POINTER = 0x0205320C
TITLE_CHORD_HOOK = 0x020531E4


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Check that A+B triggers the title transition only on the title.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('states', type=Path, nargs='+')
    args = parser.parse_args()
    rom = args.rom.resolve()
    emu = DeSmuME()
    transitions = [0]
    sounds: list[int] = []
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        emu.memory.register_exec(
            TITLE_CHORD_HOOK,
            lambda _address, _size: transitions.__setitem__(0, transitions[0] + 1),
        )
        emu.memory.register_exec(
            0x0200C320,
            lambda _address, _size: sounds.append(
                emu.memory.register_arm9.r1 & 0xFFFFFFFF
            ),
        )
        memory = emu.memory.unsigned
        for _ in range(2400):
            run_frames(emu, 1)
            title = memory.read_long(TITLE_POINTER)
            if (0x02000000 <= title < 0x02400000
                    and memory.read_long(title + 0xBB4) == 1
                    and memory.read_long(title + 0xC0C)):
                break
        else:
            raise AssertionError('Title never became ready')
        run_frames(emu, 180)
        initial_flag = memory.read_long(title + 0xC3C)
        for key in (Keys.KEY_A, Keys.KEY_B):
            before = transitions[0]
            press(emu, key, hold=8, after=90)
            assert transitions[0] == before, 'A single button triggered the A+B shortcut'
            assert memory.read_long(title + 0xC3C) == initial_flag, (
                'A single button advanced the title'
            )
        press(emu, Keys.KEY_A, Keys.KEY_B, hold=8, after=360)
        assert transitions[0] > 0 and 0x3B in sounds and 46 in {
            overlay for _, overlay in identify_overlay(emu, rom)
        }, 'A+B did not open the save menu'
        print('title_chord=only_ab', flush=True)

        for path in args.states:
            emu.savestate.load_file(str(path.resolve()))
            emu.volume_set(0)
            run_frames(emu, 8)
            before = transitions[0]
            title_mask_before = memory.read_long(0x0203812C) & 0x20000
            sounds.clear()
            overlays_before = [overlay for _, overlay in identify_overlay(emu, rom)[:3]]
            press(emu, Keys.KEY_A, Keys.KEY_B, hold=8, after=60)
            hits = transitions[0] - before
            overlays_after = [overlay for _, overlay in identify_overlay(emu, rom)[:3]]
            print(f'{path.name} overlays={overlays_before}->{overlays_after} '
                  f'title_hook_visits={hits} sounds={sounds} '
                  f'running={emu.is_running()}', flush=True)
            assert (0x3B not in sounds
                    and (memory.read_long(0x0203812C) & 0x20000)
                    == title_mask_before), (
                f'Title chord leaked into {path.name}'
            )
            assert emu.is_running(), f'Emulator stopped in {path.name}'
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()

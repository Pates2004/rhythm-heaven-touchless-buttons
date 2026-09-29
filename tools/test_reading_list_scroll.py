from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import identify_overlay, press, run_frames


UPDATE_ADDRESS = 0x022884B0
RENDER_ADDRESS = 0x0228937C


def word(emu: DeSmuME, address: int) -> int:
    return emu.memory.unsigned.read_long(address) & 0xFFFFFFFF


def main() -> None:
    parser = argparse.ArgumentParser(description='Exercise all 32 reading list positions.')
    parser.add_argument('rom', type=Path)
    parser.add_argument('savestate', type=Path)
    args = parser.parse_args()

    rom = args.rom.resolve()
    emu = DeSmuME()
    scenes = []
    renders = []
    sounds = []
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        emu.savestate.load_file(str(args.savestate.resolve()))
        emu.memory.register_exec(
            UPDATE_ADDRESS,
            lambda _address, _size: scenes.append(emu.memory.register_arm9.r0 & 0xFFFFFFFF),
        )
        emu.memory.register_exec(
            RENDER_ADDRESS,
            lambda _address, _size: renders.append(emu.memory.register_arm9.r2 & 0xFFFFFFFF),
        )
        emu.memory.register_exec(
            0x0200C320,
            lambda _address, _size: sounds.append(emu.memory.register_arm9.r1 & 0xFFFFFFFF),
        )
        run_frames(emu, 4)
        if not scenes:
            raise AssertionError('Reading list update was not called')
        scene = scenes[0]
        count = word(emu, scene + 0xBB4)
        if count != 32:
            raise AssertionError(f'Expected 32 reading entries, found {count}')

        # This save has only two entries available. Enable the predicate in the
        # emulator RAM solely to exercise the real 32-row scrolling machinery.
        predicate = word(emu, scene + 0xBBC)
        if not 0x02287660 <= predicate < 0x02298000:
            raise AssertionError(f'Unexpected availability predicate: 0x{predicate:08x}')
        emu.memory.write(predicate, predicate + 8, 1, bytes.fromhex('0100a0e31eff2fe1'))

        offsets = []
        for _ in range(count):
            press(emu, Keys.KEY_DOWN, hold=1, after=10)
            offsets.append(word(emu, scene + 0xBC0))
            if not any(overlay_id == 48 for _, overlay_id in identify_overlay(emu, rom)[:3]):
                raise AssertionError('Navigation left the reading list')

        if offsets[:4] != [0] * 4 or offsets[4] != 1:
            raise AssertionError(f'Viewport moved at the wrong row: {offsets[:7]}')
        if max(offsets) != count - 5 or offsets[-2:] != [count - 5] * 2:
            raise AssertionError(f'Viewport did not stop at the last row: {offsets}')
        before_sounds = len(sounds)
        press(emu, Keys.KEY_DOWN, hold=1, after=10)
        if word(emu, scene + 0xBC0) != count - 5 or 0x35 in sounds[before_sounds:]:
            raise AssertionError('Reading cursor moved or sounded past the last row')
        if len(renders) < count - 5:
            raise AssertionError(f'Viewport was not redrawn: {len(renders)} renders')

        # The 32nd Down reaches Back after the 32 reading entries.
        for _ in range(count):
            press(emu, Keys.KEY_UP, hold=1, after=10)
        assert word(emu, scene + 0xBC0) == 0
        before_sounds = len(sounds)
        press(emu, Keys.KEY_UP, hold=1, after=10)
        assert word(emu, scene + 0xBC0) == 0 and 0x35 not in sounds[before_sounds:]

        press(emu, Keys.KEY_A, hold=8, after=180)
        if not any(overlay_id == 49 for _, overlay_id in identify_overlay(emu, rom)[:3]):
            raise AssertionError('The first entry could not open after scrolling')

        print(f'reading_list_scroll=ok bounded_rows={count} renders={len(renders)} max_offset={max(offsets)}')
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()

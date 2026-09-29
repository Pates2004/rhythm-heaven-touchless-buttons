from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import changed_pixels, identify_overlay, press, run_frames, touch


UPDATE_ADDRESS = 0x02287BA8


def word(emu: DeSmuME, address: int) -> int:
    return emu.memory.unsigned.read_long(address) & 0xFFFFFFFF


def has_overlay(emu: DeSmuME, rom: Path, overlay_id: int) -> bool:
    return any(current == overlay_id for _, current in identify_overlay(emu, rom)[:3])


def main() -> None:
    parser = argparse.ArgumentParser(description='Verify text pages and Back by buttons and touch.')
    parser.add_argument('rom', type=Path)
    parser.add_argument('savestate', type=Path)
    args = parser.parse_args()

    rom = args.rom.resolve()
    state = args.savestate.resolve()
    emu = DeSmuME()
    scenes = []
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        emu.memory.register_exec(
            UPDATE_ADDRESS,
            lambda _address, _size: scenes.append(emu.memory.register_arm9.r0 & 0xFFFFFFFF),
        )

        def load() -> int:
            emu.savestate.load_file(str(state))
            emu.volume_set(0)
            scenes.clear()
            run_frames(emu, 4)
            if not scenes or not has_overlay(emu, rom, 49):
                raise AssertionError('Reading detail overlay is not active')
            return scenes[0]

        scene = load()
        count = word(emu, scene + 0xBB4)
        if count < 3 or word(emu, scene + 0xBE4) != 0:
            raise AssertionError(f'Unexpected initial page state: count={count}')

        first = emu.screenshot()
        press(emu, Keys.KEY_RIGHT, hold=8, after=100)
        if word(emu, scene + 0xBE4) != 1 or changed_pixels(first, emu.screenshot()) == 0:
            raise AssertionError('Right did not turn to the next page')
        press(emu, Keys.KEY_A, hold=8, after=100)
        if word(emu, scene + 0xBE4) != 2:
            raise AssertionError('A did not turn to the next page')
        press(emu, Keys.KEY_LEFT, hold=8, after=100)
        if word(emu, scene + 0xBE4) != 1:
            raise AssertionError('Left did not turn to the previous page')
        press(emu, Keys.KEY_UP, hold=8, after=40)
        if word(emu, scene + 0xBE4) != 1:
            raise AssertionError('Up changed a horizontally paged detail')
        press(emu, Keys.KEY_B, hold=8, after=180)
        if not has_overlay(emu, rom, 48):
            raise AssertionError('B did not return to the reading list')

        load()
        touch(emu, 16, 160, hold=8, after=180)
        if not has_overlay(emu, rom, 48):
            raise AssertionError('Physical Back stopped working')

        print(f'reading_detail_controls=ok pages={count} button_back=ok touch_back=ok')
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()

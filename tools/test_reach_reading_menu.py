from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import identify_overlay, press, run_frames


CURSOR_INDEX = 0x0228F20C
GAME_SELECT_UPDATE = 0x0228ACAC


def word(emu: DeSmuME, address: int) -> int:
    return emu.memory.unsigned.read_long(address) & 0xFFFFFFFF


def main() -> None:
    parser = argparse.ArgumentParser(description='Reach Read Something from Game Select.')
    parser.add_argument('rom', type=Path)
    parser.add_argument('savestate', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--destination', choices=('reading', 'music'), default='reading')
    args = parser.parse_args()

    rom = args.rom.resolve()
    destination = args.output.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    emu = DeSmuME()
    game_scene = [0]
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        emu.memory.register_exec(
            GAME_SELECT_UPDATE,
            lambda _address, _size: game_scene.__setitem__(
                0, emu.memory.register_arm9.r0 & 0xFFFFFFFF
            ),
        )
        emu.savestate.load_file(str(args.savestate.resolve()))
        run_frames(emu, 180)
        if not any(overlay_id == 18 for _, overlay_id in identify_overlay(emu, rom)[:3]):
            raise AssertionError('Game Select overlay was not loaded')
        if game_scene[0] and word(emu, game_scene[0] + 0x118C):
            press(emu, Keys.KEY_B, hold=8, after=240)
            assert not word(emu, game_scene[0] + 0x118C), (
                'B did not close the initial game description'
            )

        visited = []
        for _ in range(56):
            current = word(emu, CURSOR_INDEX)
            visited.append(current)
            if current == 25:
                break
            press(emu, Keys.KEY_RIGHT, hold=1, after=12)
        else:
            raise AssertionError(f'Cafe not reachable by D-pad: {visited}')

        press(emu, Keys.KEY_A, hold=8, after=240)
        for _ in range(5):
            press(emu, Keys.KEY_A, hold=8, after=180)
        for _ in range(2 if args.destination == 'reading' else 1):
            press(emu, Keys.KEY_RIGHT, hold=8, after=90)
        press(emu, Keys.KEY_A, hold=8, after=240)
        overlays = identify_overlay(emu, rom)[:3]
        if not any(overlay_id == 48 for _, overlay_id in overlays):
            raise AssertionError(f'Cafe list was not opened: {overlays}')

        emu.savestate.save_file(str(destination.with_suffix('.dst')))
        emu.screenshot().save(destination.with_suffix('.png'))
        print(f'{args.destination}_menu=ok visited={visited} overlays={overlays}')
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()

from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import identify_overlay, press, run_frames


TILE_INDICES = list(range(25)) + list(range(30, 55))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('rom', type=Path)
    parser.add_argument('savestate', type=Path)
    args = parser.parse_args()
    rom = args.rom.resolve()
    emu = DeSmuME()
    scene = [0]
    try:
        emu.open(str(rom))
        emu.volume_set(0)

        def capture(_address: int, _size: int) -> None:
            scene[0] = emu.memory.register_arm9.r0 & 0xFFFFFFFF

        emu.memory.register_exec(0x0228ACAC, capture)
        emu.savestate.load_file(str(args.savestate.resolve()))
        emu.volume_set(0)
        mem = emu.memory.unsigned

        def dump(label: str) -> None:
            if not scene[0]:
                print(label, 'scene not loaded')
                return
            tiles = {
                index: (
                    mem.read_long(scene[0] + 0xBE8 + index * 4),
                    mem.read_long(mem.read_long(scene[0] + 0xBE8 + index * 4) + 8),
                )
                for index in TILE_INDICES
            }
            enabled = [index for index, (_pointer, flag) in tiles.items() if flag]
            print(
                label,
                f'scene=0x{scene[0]:08x}',
                f'description={mem.read_long(scene[0] + 0x118C)}',
                f'selected={mem.read_long(scene[0] + 0x1190)},'
                f'{mem.read_long(scene[0] + 0x1194)}',
                f'cursor=0x{mem.read_long(0x0228F208):08x}',
                f'index={mem.read_long(0x0228F20C)}',
                f'game_state=0x{mem.read_long(0x0228F204):08x}',
                f'enabled={enabled}',
                f'first_tiles={[(index, tuple(hex(n) for n in tiles[index])) for index in TILE_INDICES[:6]]}',
                f'overlays={identify_overlay(emu, rom)[:3]}',
            )

        run_frames(emu, 4)
        dump('initial')
        for frames in (60, 180, 600):
            run_frames(emu, frames)
            dump(f'idle+{frames}')
        for name, key in (('b', Keys.KEY_B), ('right', Keys.KEY_RIGHT),
                          ('a', Keys.KEY_A), ('b2', Keys.KEY_B)):
            press(emu, key, hold=8, after=240)
            dump(name)
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()

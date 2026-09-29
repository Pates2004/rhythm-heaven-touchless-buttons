from __future__ import annotations

import argparse
from pathlib import Path

from desmume.emulator import DeSmuME
from desmume.controls import Keys

from test_button_flow import press, run_frames


def word(emu: DeSmuME, address: int) -> int:
    return emu.memory.unsigned.read_long(address) & 0xFFFFFFFF


def signed(value: int) -> int:
    return value - 0x100000000 if value & 0x80000000 else value


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument('--close-description', action='store_true')
    args = parser.parse_args()

    emu = DeSmuME()
    try:
        emu.open(str(args.rom.resolve()))
        emu.savestate.load_file(str(args.savestate.resolve()))
        run_frames(emu, 2)
        scene = emu.memory.register_arm9.r0 & 0xFFFFFFFF
        # The update hook receives the scene in r0 once per frame.
        captured: list[int] = []

        def capture(_address: int, _size: int) -> None:
            if not captured:
                captured.append(emu.memory.register_arm9.r0 & 0xFFFFFFFF)

        emu.memory.register_exec(0x0228ACAC, capture)
        run_frames(emu, 2)
        if captured:
            scene = captured[0]
        if args.close_description and word(emu, scene + 0x118C):
            press(emu, Keys.KEY_B, hold=8, after=240)
        cursor = word(emu, 0x0228F208)
        print(f"scene=0x{scene:08x} cursor=0x{cursor:08x}")
        for index in range(55):
            tile = word(emu, scene + 0xBE8 + index * 4)
            if tile and word(emu, tile) == 0x0228D3E0:
                base = tile - 0x94
                print(
                    f"{index:02d} tile=0x{tile:08x} enabled={word(emu, tile + 8)} "
                    f"state={word(emu, tile + 0x94)} "
                    f"flags84={word(emu, tile + 0x84)} "
                    f"flags88={word(emu, tile + 0x88)} "
                    f"flags90={word(emu, tile + 0x90)} "
                    f"kind98={word(emu, tile + 0x98)} "
                    f"xy=({signed(word(emu, base + 0x50))},"
                    f"{signed(word(emu, base + 0x54))}) "
                    f"col={word(emu, tile + 0x9C)} row={word(emu, tile + 0xA0)}"
                )
    finally:
        emu.destroy()


if __name__ == "__main__":
    main()

from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from disasm_nds import overlay_data
from test_button_flow import identify_overlay, press, run_frames


def refresh_helper(emu: DeSmuME, rom: Path, clear_cursor: bool = True) -> None:
    base, data = overlay_data(rom.read_bytes(), 18)
    start = 0x0228F220
    helper = data[start - base :]
    emu.memory.write(start, start + len(helper), 1, helper)
    if clear_cursor:
        emu.memory.write_long(0x0228F208, 0)
        emu.memory.write_long(0x0228F20C, 0)
        emu.memory.write_long(0x0228F210, 0)


def refresh_select_handler(emu: DeSmuME, rom: Path) -> None:
    data = rom.read_bytes()
    arm9_rom_offset = int.from_bytes(data[0x20:0x24], "little")
    arm9_address = int.from_bytes(data[0x28:0x2C], "little")
    start = 0x02038288
    offset = arm9_rom_offset + start - arm9_address
    code = data[offset : offset + 0x1C]
    emu.memory.write(start, start + len(code), 1, code)


def refresh_input_patch(emu: DeSmuME, rom: Path) -> None:
    data = rom.read_bytes()
    arm9_rom_offset = int.from_bytes(data[0x20:0x24], "little")
    arm9_address = int.from_bytes(data[0x28:0x2C], "little")
    action_mask = emu.memory.unsigned.read_long(0x0203812C)
    for start, end in ((0x020380C0, 0x020382A4), (0x02053148, 0x02053168)):
        offset = arm9_rom_offset + start - arm9_address
        code = data[offset : offset + end - start]
        emu.memory.write(start, end, 1, code)
    emu.memory.write_long(0x0203812C, action_mask)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--output", type=Path, default=Path("game_select_progress"))
    parser.add_argument("--steps", type=int, default=12)
    parser.add_argument("--keys", default="")
    parser.add_argument("--no-refresh", action="store_true")
    parser.add_argument("--keep-cursor", action="store_true")
    args = parser.parse_args()

    rom = args.rom.resolve()
    output = args.output.resolve()
    emu = DeSmuME()
    try:
        emu.open(str(rom))
        emu.savestate.load_file(str(args.savestate.resolve()))
        if not args.no_refresh:
            refresh_helper(emu, rom, clear_cursor=not args.keep_cursor)
            refresh_input_patch(emu, rom)
        run_frames(emu, 2)

        key_names = args.keys.upper() or "A" * args.steps
        key_map = {
            "A": Keys.KEY_A,
            "B": Keys.KEY_B,
            "S": Keys.KEY_SELECT,
            "U": Keys.KEY_UP,
            "D": Keys.KEY_DOWN,
            "L": Keys.KEY_LEFT,
            "R": Keys.KEY_RIGHT,
        }
        for step, key_name in enumerate(key_names, 1):
            press(emu, key_map[key_name], hold=8, after=180)
            stem = output.with_name(f"{output.name}_a{step:02d}")
            emu.screenshot().save(stem.with_suffix(".png"))
            emu.savestate.save_file(str(stem.with_suffix(".dst")))
            print(
                f"{key_name}{step:02d} overlay={identify_overlay(emu, rom)[:3]} "
                f"pc=0x{emu.memory.register_arm9.r15 & 0xFFFFFFFF:08x}"
            )
    finally:
        emu.destroy()


if __name__ == "__main__":
    main()

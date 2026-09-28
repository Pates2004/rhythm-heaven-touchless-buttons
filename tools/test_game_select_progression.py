from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from disasm_nds import overlay_data
from test_button_flow import identify_overlay, press, run_frames, touch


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
    ranges = [
        (0x02005EA0, 0x02005EA4),
        (0x02006414, 0x02006418),
        (0x02038064, 0x020380B4),
        (0x020380C0, 0x020382A4),
        (0x02053148, 0x0205319C),
    ]
    for start, end in ranges:
        offset = arm9_rom_offset + start - arm9_address
        code = data[offset : offset + end - start]
        emu.memory.write(start, end, 1, code)
    emu.memory.write_long(0x0203812C, action_mask)

    autoload_start_offset = arm9_rom_offset + 0x02000B9C - arm9_address
    autoload_end_offset = arm9_rom_offset + 0x02000BA0 - arm9_address
    autoload_start = int.from_bytes(
        data[autoload_start_offset : autoload_start_offset + 4], "little"
    )
    autoload_end = int.from_bytes(
        data[autoload_end_offset : autoload_end_offset + 4], "little"
    )
    if autoload_end - autoload_start <= 0x18:
        return

    records = []
    table_offset = arm9_rom_offset + autoload_start - arm9_address
    for offset in range(table_offset, table_offset + autoload_end - autoload_start, 12):
        records.append(
            tuple(int.from_bytes(data[offset + field : offset + field + 4], "little")
                  for field in (0, 4, 8))
        )
    source_address = autoload_start - sum(size for _, size, _ in records)
    for destination, size, _ in records:
        if destination == 0x02296F80:
            arena_low = emu.memory.unsigned.read_long(0x027FFDA0) & 0xFFFFFFFF
            if arena_low and arena_low <= destination:
                raise RuntimeError(
                    "Savestate predates the ARM9 autoload reservation; cold boot is required"
                )
            source_offset = arm9_rom_offset + source_address - arm9_address
            code = data[source_offset : source_offset + size]
            emu.memory.write(destination, destination + size, 1, code)
            break
        source_address += size


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--output", type=Path, default=Path("game_select_progress"))
    parser.add_argument("--steps", type=int, default=12)
    parser.add_argument("--keys", default="")
    parser.add_argument("--no-refresh", action="store_true")
    parser.add_argument("--keep-cursor", action="store_true")
    parser.add_argument("--touch-x", type=int, default=108)
    parser.add_argument("--touch-y", type=int, default=114)
    parser.add_argument(
        "--unlock-medal-entry",
        action="store_true",
        help="Clear the live Medal Corner button lock for menu diagnostics.",
    )
    args = parser.parse_args()

    rom = args.rom.resolve()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    emu = DeSmuME()
    scene = [0]
    try:
        emu.open(str(rom))
        emu.volume_set(0)

        def capture_scene(_address: int, _size: int) -> None:
            scene[0] = emu.memory.register_arm9.r0 & 0xFFFFFFFF

        emu.savestate.load_file(str(args.savestate.resolve()))
        emu.volume_set(0)
        emu.memory.register_exec(0x0228ACAC, capture_scene)
        if not args.no_refresh:
            refresh_helper(emu, rom, clear_cursor=not args.keep_cursor)
            refresh_input_patch(emu, rom)
        run_frames(emu, 2)
        if args.unlock_medal_entry:
            if not 0x02000000 <= scene[0] < 0x02400000:
                raise RuntimeError("Game Select scene update was not called")
            medal_button = emu.memory.unsigned.read_long(scene[0] + 0xF0C)
            if not 0x02000000 <= medal_button < 0x02400000:
                raise RuntimeError("Medal Corner button was not found")
            emu.memory.write_long(medal_button + 0x64, 0)

        key_names = args.keys.upper() or "A" * args.steps
        key_map = {
            "A": Keys.KEY_A,
            "B": Keys.KEY_B,
            "P": Keys.KEY_START,
            "S": Keys.KEY_SELECT,
            "U": Keys.KEY_UP,
            "D": Keys.KEY_DOWN,
            "L": Keys.KEY_LEFT,
            "R": Keys.KEY_RIGHT,
        }
        for step, key_name in enumerate(key_names, 1):
            if key_name == "T":
                touch(
                    emu,
                    args.touch_x,
                    args.touch_y,
                    hold=8,
                    after=180,
                )
            elif key_name == "W":
                run_frames(emu, 180)
            else:
                press(emu, key_map[key_name], hold=8, after=180)
            stem = output.with_name(f"{output.name}_a{step:02d}")
            emu.screenshot().save(stem.with_suffix(".png"))
            emu.savestate.save_file(str(stem.with_suffix(".dst")))
            print(
                f"{key_name}{step:02d} overlay={identify_overlay(emu, rom)[:3]} "
                f"cursor={emu.memory.unsigned.read_long(0x0228F20C)} "
                f"pc=0x{emu.memory.register_arm9.r15 & 0xFFFFFFFF:08x}"
            )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()

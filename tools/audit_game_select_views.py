from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from build_touchless_buttons import assemble
from test_button_flow import press, run_frames
from test_game_select_progression import refresh_helper, refresh_input_patch


VIEW_X_INSTRUCTION = 0x0228F460
VIEW_Y_INSTRUCTION = 0x0228F464
VIEW_ROW_INSTRUCTION = 0x0228F450
VIEW_COLUMN_INSTRUCTION = 0x0228F454


def write_instruction(emu: DeSmuME, address: int, source: str) -> None:
    code = assemble(address, source)
    if len(code) != 4:
        raise ValueError(f"Expected one ARM instruction at 0x{address:08x}")
    emu.memory.write(address, address + 4, 1, code)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Capture every original Game Select cover position."
    )
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    rom = args.rom.resolve()
    savestate = args.savestate.resolve()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)

    emu = DeSmuME()
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        for row in (-1, 0, 1):
            for column in range(6):
                emu.savestate.load_file(str(savestate))
                refresh_helper(emu, rom, clear_cursor=False)
                refresh_input_patch(emu, rom)
                run_frames(emu, 2)

                if row < 0:
                    write_instruction(emu, VIEW_X_INSTRUCTION, "mvn r1, #0x3f")
                else:
                    write_instruction(
                        emu, VIEW_X_INSTRUCTION, f"mov r1, #{row * 64}"
                    )
                write_instruction(
                    emu, VIEW_Y_INSTRUCTION, f"mov r2, #{column * 43}"
                )
                write_instruction(
                    emu, VIEW_ROW_INSTRUCTION, f"mov r0, #{1 - row}"
                )
                write_instruction(
                    emu, VIEW_COLUMN_INSTRUCTION, f"mov r0, #{5 - column}"
                )

                press(emu, Keys.KEY_DOWN, hold=8, after=240)
                image = output / f"view_r{row + 1}_c{column}.png"
                emu.screenshot().save(image)
                print(image)
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()

from __future__ import annotations

import argparse
from pathlib import Path

from desmume.emulator import DeSmuME

from test_button_flow import identify_overlay, run_frames
from test_game_select_progression import refresh_input_patch


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--state-output", type=Path)
    parser.add_argument("--redirects", type=int, default=1)
    parser.add_argument("--frames", type=int, default=1800)
    parser.add_argument("--target-offset", type=lambda value: int(value, 0), default=0)
    parser.add_argument("--command", type=int, default=1)
    parser.add_argument("--function", type=lambda value: int(value, 0), default=0x0228301C)
    args = parser.parse_args()

    rom = args.rom.resolve()
    emu = DeSmuME()
    redirected = [0]
    updates = [0]
    scene = [0]
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        emu.savestate.load_file(str(args.savestate.resolve()))
        refresh_input_patch(emu, rom)
        emu.volume_set(0)

        def skip_update(_address: int, _size: int) -> None:
            updates[0] += 1
            if redirected[0] >= args.redirects or updates[0] % 240 != 1:
                return
            regs = emu.memory.register_arm9
            scene[0] = regs.r0 & 0xFFFFFFFF
            if args.target_offset:
                regs.r0 = emu.memory.unsigned.read_long(
                    scene[0] + args.target_offset
                )
            regs.r1 = args.command
            regs.r15 = args.function
            redirected[0] += 1

        emu.memory.register_exec(0x02288530, skip_update)
        run_frames(emu, args.frames)
        emu.screenshot().save(args.output.resolve())
        if args.state_output:
            emu.savestate.save_file(str(args.state_output.resolve()))
        print(
            f"redirected={redirected[0]} scene=0x{scene[0]:08x} "
            f"overlays={identify_overlay(emu, rom)[:5]} "
            f"running={emu.is_running()}"
        )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()

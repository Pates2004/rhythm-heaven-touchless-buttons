from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import identify_overlay, press, run_frames, touch
from test_game_select_progression import refresh_input_patch


KEYS = {
    "A": Keys.KEY_A,
    "B": Keys.KEY_B,
    "U": Keys.KEY_UP,
    "D": Keys.KEY_DOWN,
    "L": Keys.KEY_LEFT,
    "R": Keys.KEY_RIGHT,
    "S": Keys.KEY_SELECT,
    "P": Keys.KEY_START,
    "X": Keys.KEY_X,
    "Y": Keys.KEY_Y,
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Trace buttons across menu overlays.")
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--keys", required=True)
    parser.add_argument("--after", type=int, default=180)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--touch-x", type=int, default=128)
    parser.add_argument("--touch-y", type=int, default=96)
    parser.add_argument("--no-refresh", action="store_true")
    args = parser.parse_args()

    rom = args.rom.resolve()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    emu = DeSmuME()
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        emu.savestate.load_file(str(args.savestate.resolve()))
        if not args.no_refresh:
            refresh_input_patch(emu, rom)
        run_frames(emu, 6)
        for step, key in enumerate(args.keys.upper(), 1):
            if key == "W":
                run_frames(emu, args.after)
            elif key == "T":
                touch(
                    emu, args.touch_x, args.touch_y, hold=8, after=args.after
                )
            else:
                press(emu, KEYS[key], hold=8, after=args.after)
            overlays = identify_overlay(emu, rom)[:3]
            pc = emu.memory.register_arm9.r15 & 0xFFFFFFFF
            stem = output.with_name(f"{output.name}_{step:02d}_{key}")
            emu.screenshot().save(stem.with_suffix(".png"))
            emu.savestate.save_file(str(stem.with_suffix(".dst")))
            print(f"{key}{step:02d} overlays={overlays} pc=0x{pc:08x}")
            if not emu.is_running():
                raise RuntimeError("Emulator stopped during the menu trace")
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()

from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import press, run_frames
from test_game_select_progression import refresh_input_patch


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("practice_state", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--no-refresh", action="store_true")
    parser.add_argument('--skip-tutorial', action='store_true')
    args = parser.parse_args()

    emu = DeSmuME()
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)
        emu.savestate.load_file(str(args.practice_state.resolve()))
        if not args.no_refresh:
            refresh_input_patch(emu, args.rom.resolve())
        run_frames(emu, 4)
        if args.skip_tutorial:
            press(emu, Keys.KEY_SELECT, hold=8, after=180)
        press(emu, Keys.KEY_START, hold=8, after=30)
        emu.screenshot().save(args.output.with_suffix(".png"))
        emu.savestate.save_file(str(args.output.resolve()))
        print(
            f"saved={args.output.resolve()} running={emu.is_running()} "
            f"pc=0x{emu.memory.register_arm9.r15 & 0xffffffff:08x}"
        )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()

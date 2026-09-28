from __future__ import annotations

import argparse
from pathlib import Path

from desmume.emulator import DeSmuME

from test_button_flow import changed_pixels, run_frames, touch
from test_game_select_progression import refresh_input_patch


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    args = parser.parse_args()

    rom = args.rom.resolve()
    state = args.savestate.resolve()
    emu = DeSmuME()
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        hits: list[tuple[int, int, int]] = []
        for y in range(0, 64, 8):
            for x in range(0, 256, 16):
                emu.savestate.load_file(str(state))
                refresh_input_patch(emu, rom)
                emu.volume_set(0)
                run_frames(emu, 2)
                before = emu.screenshot()
                touch(emu, x, y, hold=8, after=90)
                changed = changed_pixels(before, emu.screenshot())
                if changed:
                    hits.append((x, y, changed))
        print(f"hits={hits}")
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()

from __future__ import annotations

import argparse
from pathlib import Path

from desmume.emulator import DeSmuME

from test_button_flow import identify_overlay, run_frames
from test_game_select_progression import refresh_helper, refresh_input_patch
from profile_flags import unlock_profile


PROFILE_FALLBACK = 0x022A4F24


def read_bytes(emu: DeSmuME, address: int, size: int) -> bytes:
    return bytes(emu.memory.unsigned[address : address + size])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--output", type=Path, default=Path("diagnostics/unlocked"))
    parser.add_argument("--frames", type=int, default=180)
    args = parser.parse_args()

    rom = args.rom.resolve()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    emu = DeSmuME()
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        emu.savestate.load_file(str(args.savestate.resolve()))
        emu.volume_set(0)
        refresh_helper(emu, rom)
        refresh_input_patch(emu, rom)
        run_frames(emu, 2)

        game_state = emu.memory.unsigned.read_long(0x0228F204)
        profile = game_state if 0x02000000 <= game_state < 0x02400000 else PROFILE_FALLBACK
        before = read_bytes(emu, profile, 0x80)
        unlock_profile(emu, profile)
        run_frames(emu, args.frames)
        after = read_bytes(emu, profile, 0x80)

        emu.screenshot().save(output.with_suffix(".png"))
        emu.savestate.save_file(str(output.with_suffix(".dst")))
        print(f"game_state=0x{game_state:08x} profile=0x{profile:08x}")
        print(f"before={before.hex(' ')}")
        print(f"after ={after.hex(' ')}")
        print(f"overlays={identify_overlay(emu, rom)[:5]}")
        print(f"wrote={output.with_suffix('.dst')}")
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()

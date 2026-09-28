from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from disasm_nds import overlay_data
from test_button_flow import identify_overlay, press, run_frames
from test_game_select_progression import refresh_input_patch


OVERLAY_ID = 57
UPDATE_ADDRESS = 0x02287DD4
CURSOR_SOUND = 0x35


def word(emu: DeSmuME, address: int) -> int:
    return emu.memory.unsigned.read_long(address) & 0xFFFFFFFF


def refresh_update_hook(emu: DeSmuME, rom: Path) -> None:
    base, overlay = overlay_data(rom.read_bytes(), OVERLAY_ID)
    offset = UPDATE_ADDRESS - base
    emu.memory.write(UPDATE_ADDRESS, UPDATE_ADDRESS + 4, 1, overlay[offset : offset + 4])


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Verify button controls in the Battle signup menu."
    )
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument('--no-refresh', action='store_true')
    args = parser.parse_args()

    rom = args.rom.resolve()
    emu = DeSmuME()
    scenes: list[int] = []
    sounds: list[int] = []
    callbacks: list[int] = []
    try:
        emu.open(str(rom))
        emu.volume_set(0)

        def load() -> None:
            emu.savestate.load_file(str(args.savestate.resolve()))
            if not args.no_refresh:
                refresh_input_patch(emu, rom)
                refresh_update_hook(emu, rom)
            emu.volume_set(0)
            scenes.clear()
            sounds.clear()
            callbacks.clear()
            run_frames(emu, 4)
            if not scenes:
                raise RuntimeError("Battle signup scene was not found")

        def capture_scene(_address: int, _size: int) -> None:
            scene = emu.memory.register_arm9.r0 & 0xFFFFFFFF
            if 0x02000000 <= scene < 0x02400000:
                scenes[:] = [scene]

        def capture_sound(_address: int, _size: int) -> None:
            sounds.append(emu.memory.register_arm9.r1 & 0xFFFFFFFF)

        def capture_callback(_address: int, _size: int) -> None:
            callbacks.append(emu.memory.register_arm9.r1 & 0xFFFFFFFF)

        emu.memory.register_exec(UPDATE_ADDRESS, capture_scene)
        emu.memory.register_exec(0x0200C320, capture_sound)
        emu.memory.register_exec(0x02287FAC, capture_callback)

        load()
        scene = scenes[0]
        beginner = word(emu, scene + 0xBEC)
        pros = word(emu, scene + 0xBF0)
        back = word(emu, scene + 0xBE8)
        if not all((beginner, pros, back)):
            raise AssertionError("Battle signup buttons are missing")

        sounds.clear()
        press(emu, Keys.KEY_DOWN, hold=8, after=30)
        if CURSOR_SOUND not in sounds:
            raise AssertionError(f"No cursor sound after navigation: {sounds}")

        # Both enrolment choices must reach their original touch callbacks.
        load()
        press(emu, Keys.KEY_A, hold=8, after=180)
        if beginner not in callbacks:
            raise AssertionError(
                f"A did not activate Beginner: callbacks={callbacks} "
                f"overlays={identify_overlay(emu, rom)[:5]}"
            )

        load()
        press(emu, Keys.KEY_DOWN, hold=8, after=30)
        press(emu, Keys.KEY_A, hold=8, after=180)
        if pros not in callbacks:
            raise AssertionError(
                f"A did not activate Pros: callbacks={callbacks} "
                f"overlays={identify_overlay(emu, rom)[:5]}"
            )

        load()
        press(emu, Keys.KEY_B, hold=8, after=180)
        overlays = identify_overlay(emu, rom)
        if back not in callbacks:
            raise AssertionError(
                f"B did not activate Back: callbacks={callbacks} "
                f"overlays={overlays[:5]}"
            )

        print(
            "signup_menu_controls=ok "
            f"scene=0x{scene:08x} buttons="
            f"0x{beginner:08x}/0x{pros:08x}/0x{back:08x}"
        )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()

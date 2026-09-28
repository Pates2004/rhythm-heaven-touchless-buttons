from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import changed_pixels, identify_overlay, press, run_frames


def overlay_ids(emu: DeSmuME, rom: Path) -> list[int]:
    return [overlay_id for _, overlay_id in identify_overlay(emu, rom)[:3]]


def save_screen(emu: DeSmuME, prefix: Path, suffix: str) -> None:
    emu.screenshot().save(prefix.with_name(prefix.name + suffix + ".png"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--output", type=Path, default=Path("post_practice"))
    parser.add_argument(
        "--menu-state", type=Path, default=Path("game_select_ready.dst")
    )
    args = parser.parse_args()

    rom = args.rom.resolve()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    args.menu_state.resolve().parent.mkdir(parents=True, exist_ok=True)
    emu = DeSmuME()
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        emu.savestate.load_file(str(args.savestate.resolve()))
        emu.volume_set(0)
        run_frames(emu, 2)
        previous = emu.screenshot()
        save_screen(emu, output, "_start")
        print(f"start_overlay={identify_overlay(emu, rom)[:3]}")

        reached_game_select = False
        for index in range(1, 25):
            press(emu, Keys.KEY_A, hold=8, after=240)
            current = emu.screenshot()
            save_screen(emu, output, f"_advance_{index}")
            ids = overlay_ids(emu, rom)
            print(
                f"advance_{index}_changed={changed_pixels(previous, current)} "
                f"overlay={identify_overlay(emu, rom)[:3]}"
            )
            previous = current
            if 18 in ids:
                reached_game_select = True
                break

        if not reached_game_select:
            raise RuntimeError("Game Select was not reached after practice")

        run_frames(emu, 600)
        save_screen(emu, output, "_menu_ready")
        print(f"menu_overlay={identify_overlay(emu, rom)[:3]}")
        emu.savestate.save_file(str(args.menu_state.resolve()))

        for name, key in (
            ("up", Keys.KEY_UP),
            ("down", Keys.KEY_DOWN),
            ("left", Keys.KEY_LEFT),
            ("right", Keys.KEY_RIGHT),
        ):
            before = emu.screenshot()
            press(emu, key, hold=8, after=120)
            current = emu.screenshot()
            save_screen(emu, output, "_" + name)
            print(
                f"{name}_changed={changed_pixels(before, current)} "
                f"overlay={identify_overlay(emu, rom)[:3]}"
            )

        before = emu.screenshot()
        press(emu, Keys.KEY_B, hold=8, after=120)
        current = emu.screenshot()
        save_screen(emu, output, "_b")
        print(
            f"b_changed={changed_pixels(before, current)} "
            f"overlay={identify_overlay(emu, rom)[:3]}"
        )

        print(
            f"running={emu.is_running()} "
            f"pc=0x{emu.memory.register_arm9.r15 & 0xFFFFFFFF:08x}"
        )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()

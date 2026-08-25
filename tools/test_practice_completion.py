from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import changed_pixels, identify_overlay, press, run_frames


PRACTICE_SCENE = 0x022AAF68


def scene_fields(emu: DeSmuME) -> tuple[int, ...]:
    return tuple(
        emu.memory.unsigned.read_long(PRACTICE_SCENE + offset)
        for offset in range(0xBB4, 0xBE0, 4)
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--output", type=Path, default=Path("practice_completion"))
    parser.add_argument("--attempts", type=int, default=8)
    parser.add_argument("--final-state", type=Path)
    args = parser.parse_args()

    emu = DeSmuME()
    try:
        emu.open(str(args.rom.resolve()))
        emu.savestate.load_file(str(args.savestate.resolve()))
        run_frames(emu, 2)
        previous = emu.screenshot()
        print(
            f"start_fields={scene_fields(emu)} "
            f"overlay={identify_overlay(emu, args.rom.resolve())[:3]}"
        )

        for attempt in range(1, args.attempts + 1):
            press(emu, Keys.KEY_B, hold=8, after=360)
            current = emu.screenshot()
            current.save(
                args.output.with_name(args.output.name + f"_b_{attempt}.png")
            )
            overlays = identify_overlay(emu, args.rom.resolve())[:3]
            print(
                f"b_{attempt}_changed={changed_pixels(previous, current)} "
                f"fields={scene_fields(emu)} overlay={overlays}"
            )
            previous = current
            if not any(overlay_id == 15 for _, overlay_id in overlays):
                break

        for attempt in range(1, 7):
            press(emu, Keys.KEY_A, hold=8, after=360)
            current = emu.screenshot()
            current.save(
                args.output.with_name(args.output.name + f"_a_{attempt}.png")
            )
            overlays = identify_overlay(emu, args.rom.resolve())[:3]
            print(
                f"a_{attempt}_changed={changed_pixels(previous, current)} "
                f"fields={scene_fields(emu)} overlay={overlays}"
            )
            previous = current
            if not any(overlay_id == 15 for _, overlay_id in overlays):
                break

        print(
            f"running={emu.is_running()} "
            f"pc=0x{emu.memory.register_arm9.r15 & 0xFFFFFFFF:08x}"
        )
        if args.final_state:
            emu.savestate.save_file(str(args.final_state.resolve()))
            print(f"final_state={args.final_state.resolve()}")
    finally:
        emu.destroy()


if __name__ == "__main__":
    main()

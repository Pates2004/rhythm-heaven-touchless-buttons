from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import changed_pixels, identify_overlay, press, run_frames
from test_game_select_progression import refresh_input_patch


PRACTICE_UPDATE = 0x02288530
PRACTICE_SIGNAL = 0x02280C74


def scene_fields(emu: DeSmuME, scene: int) -> tuple[int, ...]:
    if not 0x02000000 <= scene < 0x02400000:
        return ()
    return tuple(
        emu.memory.unsigned.read_long(scene + offset)
        for offset in (0xBB4, 0xBC8, 0xBCC, 0xBD0, 0xBDC)
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--output", type=Path, default=Path("practice_completion"))
    parser.add_argument("--attempts", type=int, default=8)
    parser.add_argument("--after", type=int, default=360)
    parser.add_argument("--tap-hold", type=int, default=2)
    parser.add_argument("--tap-button", choices=("a", "b", "x", "y"), default="b")
    parser.add_argument("--flick-hold", type=int, default=8)
    parser.add_argument("--flick-attempts", type=int, default=6)
    parser.add_argument(
        "--flick-button", choices=("a", "b", "x", "y"), default="y"
    )
    parser.add_argument("--final-state", type=Path)
    parser.add_argument("--flick-state", type=Path)
    parser.add_argument("--no-refresh", action="store_true")
    args = parser.parse_args()
    args.output.resolve().parent.mkdir(parents=True, exist_ok=True)

    emu = DeSmuME()
    scene = [0]
    signals: list[tuple[int, int]] = []
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)
        emu.savestate.load_file(str(args.savestate.resolve()))
        if not args.no_refresh:
            refresh_input_patch(emu, args.rom.resolve())
        emu.volume_set(0)

        def capture_scene(_address: int, _size: int) -> None:
            scene[0] = emu.memory.register_arm9.r0 & 0xFFFFFFFF

        def capture_signal(_address: int, _size: int) -> None:
            registers = emu.memory.register_arm9
            signals.append((registers.r0 & 0xFFFFFFFF, registers.r1 & 0xFFFFFFFF))

        emu.memory.register_exec(PRACTICE_UPDATE, capture_scene)
        emu.memory.register_exec(PRACTICE_SIGNAL, capture_signal)
        run_frames(emu, 2)
        previous = emu.screenshot()
        print(
            f"start_scene=0x{scene[0]:08x} fields={scene_fields(emu, scene[0])} "
            f"overlay={identify_overlay(emu, args.rom.resolve())[:3]}"
        )

        # A short press is a tap. Holding an action button for multiple
        # frames lets Touchless move the synthetic contact and becomes a flick.
        tap_key = {
            "a": Keys.KEY_A,
            "b": Keys.KEY_B,
            "x": Keys.KEY_X,
            "y": Keys.KEY_Y,
        }[args.tap_button]
        for attempt in range(1, args.attempts + 1):
            press(emu, tap_key, hold=args.tap_hold, after=args.after)
            current = emu.screenshot()
            current.save(
                args.output.with_name(args.output.name + f"_{args.tap_button}_{attempt}.png")
            )
            overlays = identify_overlay(emu, args.rom.resolve())[:3]
            print(
                f"{args.tap_button}_{attempt}_changed={changed_pixels(previous, current)} "
                f"fields={scene_fields(emu, scene[0])} signals={signals[-4:]} overlay={overlays}"
            )
            previous = current
            if not any(overlay_id == 15 for _, overlay_id in overlays):
                break

        flick_key = {
            "a": Keys.KEY_A,
            "b": Keys.KEY_B,
            "x": Keys.KEY_X,
            "y": Keys.KEY_Y,
        }[args.flick_button]
        if args.flick_state:
            emu.savestate.save_file(str(args.flick_state.resolve()))
            print(f"flick_state={args.flick_state.resolve()}")
        for attempt in range(1, args.flick_attempts + 1):
            press(emu, flick_key, hold=args.flick_hold, after=args.after)
            current = emu.screenshot()
            current.save(
                args.output.with_name(args.output.name + f"_a_{attempt}.png")
            )
            overlays = identify_overlay(emu, args.rom.resolve())[:3]
            print(
                f"a_{attempt}_changed={changed_pixels(previous, current)} "
                f"fields={scene_fields(emu, scene[0])} signals={signals[-4:]} overlay={overlays}"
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
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
